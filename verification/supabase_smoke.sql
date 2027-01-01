-- Executes synthetic writes in a rolled-back subtransaction. Sequence IDs may advance.
DO $test$
DECLARE u text:= gen_random_uuid()::text; n text:=gen_random_uuid()::text; s text:=gen_random_uuid()::text;
BEGIN
 BEGIN
 INSERT INTO public."user"(id,google_id,email,name,is_active,created_at,has_credentials) VALUES(u,u,u||'@example.invalid','QA',true,now(),false);
 INSERT INTO public.notebook VALUES(n,u,'QA','active',now());
 INSERT INTO public.source(id,user_id,notebook_id,title,source_type,storage_key_or_url,status,reindexing,summary_status,created_at) VALUES(s,u,n,'QA.pdf','pdf','qa','processing',false,'pending',now());
 INSERT INTO public.message(id,notebook_id,role,content,created_at) VALUES(gen_random_uuid(),n,'user','QA',now());
 INSERT INTO public.searchhistory VALUES(gen_random_uuid(),u,n,'QA',now());
 INSERT INTO public.userratelimit VALUES(u,now(),1);
 PERFORM procrastinate_defer_jobs_v2(ARRAY[ROW('sources','ingest_source_task',0,'source_'||s,NULL,jsonb_build_object('source_id',s),NULL,'ordered')::procrastinate_job_to_defer_v2]);
 IF NOT EXISTS(SELECT FROM procrastinate_jobs j JOIN procrastinate_events e ON e.job_id=j.id WHERE j.args->>'source_id'=s) THEN RAISE EXCEPTION 'queue event missing'; END IF;
 RAISE EXCEPTION SQLSTATE 'Z0001';
 EXCEPTION WHEN SQLSTATE 'Z0001' THEN NULL;
 END;
 IF EXISTS(SELECT FROM public."user" WHERE id=u) OR EXISTS(SELECT FROM procrastinate_jobs WHERE args->>'source_id'=s) THEN RAISE EXCEPTION 'rollback failed'; END IF;
END $test$;
SELECT count(*) tables, count(*) filter(where rowsecurity) secured, count(*) filter(where has_table_privilege('anon',format('public.%I',tablename),'SELECT,INSERT,UPDATE,DELETE') or has_table_privilege('authenticated',format('public.%I',tablename),'SELECT,INSERT,UPDATE,DELETE')) browser_accessible, (select count(*) from pg_proc where pronamespace='public'::regnamespace and (has_function_privilege('anon',oid,'execute') or has_function_privilege('authenticated',oid,'execute'))) exposed_functions FROM pg_tables WHERE schemaname='public';
