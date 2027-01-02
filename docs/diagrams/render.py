"""Build the four standalone architecture plates. Coordinates are in SVG user units."""
from html import escape
from pathlib import Path

OUT = Path(__file__).parent
INK, MUTED, LINE = '#132d43', '#435b70', '#abbecd'
BLUE, TEAL, RED = '#1756a0', '#00685f', '#a33726'
ICE, MINT, ROSE = '#edf5ff', '#e5f6f1', '#fff1eb'
WHITE, PAPER = '#ffffff', '#f4f7fa'
svg = []
add = svg.append


def rect(x, y, w, h, bg=WHITE, stroke=LINE, dash='none'):
    add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{bg}" stroke="{stroke}" stroke-dasharray="{dash}"/>')


def text(x, y, value, size=16, color=INK, weight=400, anchor='start', mono=False):
    if not value:
        return
    font = 'Consolas, Liberation Mono, monospace' if mono else 'Arial, Liberation Sans, sans-serif'
    halo = ' stroke="white" stroke-width="4" paint-order="stroke"' if value in {
        'S3 write result', 'S3 PUT  ·  validated PDF bytes', 'Upsert points with new run ID',
        'Published → purge previous run', 'Delete won → purge new run'} else ''
    add(f'<text{halo} x="{x}" y="{y}" text-anchor="{anchor}" font-family="{font}" font-size="{size}" font-weight="{weight}" fill="{color}">{escape(value)}</text>')


def center(x, y, value, size=16, color=INK, weight=400):
    text(x, y, value, size, color, weight, 'middle')


def line(points, color=INK, end=True, dash='none', width=1.6):
    path = ' '.join(f'{x},{y}' for x, y in points)
    marker = f'url(#m{color[1:]})' if end else 'none'
    add(f'<polyline points="{path}" fill="none" stroke="{color}" stroke-width="{width}" stroke-dasharray="{dash}" marker-end="{marker}"/>')


def edge(x, y, u, v, color=INK, **opts):
    line([(x, y), (u, v)], color, **opts)


def start(index, title, desc, height):
    svg.clear()
    add(f'<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="{height}" viewBox="0 0 1000 {height}" role="img" aria-labelledby="title description">')
    add(f'<title id="title">{escape(title)}</title><desc id="description">{escape(desc)}</desc>')
    for color in (INK, BLUE, TEAL, RED, MUTED):
        add(f'<marker id="m{color[1:]}" markerWidth="9" markerHeight="9" refX="8" refY="4" orient="auto" markerUnits="userSpaceOnUse"><path d="M0 0L8 4L0 8Z" fill="{color}"/></marker>')
    rect(1, 1, 998, height-2, WHITE, LINE)
    rect(1, 1, 998, 5, INK, INK)
    text(30, 37, 'STUDYLM   /   ENGINEERING REFERENCE', 15, BLUE, 700, mono=True)
    text(970, 37, f'{index:02}  /  04', 15, MUTED, 700, 'end', True)
    text(30, 78, title, 31, INK, 700)
    edge(30, 98, 970, 98, LINE, end=False)


def save(name):
    (OUT / (name+'.svg')).write_text('\n'.join(svg+['</svg>', '']), encoding='utf-8')


def node(x, y, w, name, sub, color=INK, fill=WHITE):
    rect(x, y, w, 68, fill, color)
    center(x+w/2, y+27, name, 18, color, 700)
    center(x+w/2, y+51, sub, 15, MUTED)


def store(x, y, w, name, sub):
    add(f'<path d="M{x} {y+10}a{w/2} 10 0 0 1 {w} 0v65a{w/2} 10 0 0 1 -{w} 0z M{x} {y+10}a{w/2} 10 0 0 0 {w} 0" fill="{MINT}" stroke="{TEAL}"/>')
    center(x+w/2, y+44, name, 18, TEAL, 700)
    center(x+w/2, y+65, sub, 15, MUTED)


def runtime():
    start(1, 'Deployment topology and trust boundaries',
          'Production Compose design. Only the gateway binds to host loopback. Services initiate outbound calls to hosted providers.', 1070)
    node(30, 126, 215, 'Browser', 'React · Zustand')
    node(388, 126, 224, 'Host TLS proxy', 'Public HTTPS origin')
    node(754, 126, 216, 'Google OAuth', 'Identity provider')
    edge(245, 160, 388, 160, BLUE)
    center(316, 149, 'HTTPS', 15, BLUE, 700)
    line([(135,126),(135,112),(862,112),(862,126)], MUTED, dash='5 4')
    center(683, 135, 'Sign-in redirect', 14, MUTED)
    rect(24, 238, 952, 582, PAPER, MUTED, '7 4')
    text(43, 264, 'COMPOSE  /  PRIVATE NETWORK', 15, MUTED, 700, mono=True)
    edge(500,194,500,274,BLUE)
    text(515,221,'127.0.0.1:8080 → 80',15,BLUE,600,mono=True)
    node(385,274,230,'Caddy','Path routing · proxy',BLUE,ICE)
    node(55,274,204,'Next.js  :3000','HTML and assets')
    edge(385,308,259,308,BLUE)
    center(322,297,'UI routes',15,BLUE)
    edge(500,342,500,405,BLUE)
    text(513,369,'/api/*   /sources/*',15,BLUE,600,mono=True)
    text(513,388,'REST · SSE · HTTP Range',15,BLUE)
    rect(55,405,552,187,WHITE,BLUE)
    rect(55,405,552,38,BLUE,BLUE)
    text(71,430,'FastAPI   /   :8000',19,WHITE,700)
    text(590,430,'API PROCESS',14,WHITE,700,'end',True)
    for i,(a,b) in enumerate([('Access','JWT, origin, notebook owner, quota'),('Endpoints','Sources, chat, quizzes and reviews'),('Retrieval','Dense search, reranking and citations')]):
        text(72,468+27*i,a,16,BLUE,700)
        text(190,468+27*i,b)
    rect(70,540,522,38,ICE,'none')
    text(81,565,'Embedded worker',16,BLUE,700)
    text(249,565,'Supervised by the API lifespan',16)
    rect(715,405,230,187,WHITE,TEAL)
    rect(715,405,230,38,TEAL,TEAL)
    center(830,430,'Dedicated worker',18,WHITE,700)
    for i,t in enumerate(['Procrastinate CLI','PDF extraction + OCR','Transcript ingestion','Chunking + indexing','Deletion + cleanup']):
        text(731,467+25*i,t,16)
    store(55,698,245,'PostgreSQL  :5432','App data + job queue')
    store(385,698,230,'Qdrant  :6333','Vectors + chunk payload')
    edge(115,592,115,699,BLUE)
    text(128,621,'SQL',15,BLUE,700)
    edge(500,592,500,698,BLUE)
    text(510,621,'Search',15,BLUE,700)
    edge(237,592,237,699,TEAL,dash='6 4')
    edge(488,648,512,648,PAPER,end=False,width=9)
    line([(766,592),(766,648),(237,648)],TEAL,False,'6 4')
    add(f'<circle cx="237" cy="648" r="4" fill="{TEAL}"/>')
    text(252,639,'Claim jobs · update status',15,TEAL,700)
    line([(875,592),(875,678),(575,678),(575,699)],TEAL)
    text(728,699,'Upsert / purge',15,TEAL,700)
    text(177,805,'pgdata',15,TEAL,600,'middle',True)
    text(500,805,'qdrant_data',15,TEAL,600,'middle',True)
    text(30,856,'OUTBOUND HTTPS   /   SERVICE ACCESS',15,MUTED,700,mono=True)
    for i,(name,api,job) in enumerate([('Provider','API handlers','Ingestion and cleanup jobs'),('S3-compatible bucket','Upload, range reads and deletion','Fetch originals and remove objects'),('Gemini','Query vectors and generation','Embed document passages'),('YouTube','Accept video links','Check content and fetch captions')]):
        y=870+i*36
        rect(30,y,940,36,INK if not i else (PAPER if i%2 else WHITE),'none')
        for x,t in zip((46,270,626),(name,api,job)):
            text(x,y+24,t,16,WHITE if not i else INK,700 if not i or x==46 else 400)
    text(30,1047,'Optional metrics path',16,BLUE,700)
    text(219,1047,'FastAPI   →   OpenTelemetry   →   Prometheus   →   Grafana',16)
    save('runtime')


def ingestion():
    start(2,'PDF ingestion and index publication','Sequence diagram. Time runs downwards. Database transactions do not span remote storage or model calls.',1198)
    xs=[86,237,405,574,747,912]
    for x,t in zip(xs,['Browser','FastAPI','PostgreSQL','Worker','S3 / Gemini','Qdrant']):
        rect(x-61,121,122,40,INK,INK)
        center(x,147,t,16,WHITE,700)
        edge(x,161,x,1110,LINE,end=False,dash='5 4')
    # Keep lifelines clear of annotations spanning multiple participants.
    for x,y,w,h in [(255,396,550,27),(434,489,335,122),(435,619,345,49),
                    (34,800,360,52),(35,952,346,28),(34,1036,266,75)]:
        rect(x,y,w,h,WHITE,'none')
    def phase(y,s):
        rect(24,y,952,33,ICE,'none')
        text(37,y+22,s,15,BLUE,700,mono=True)
    def msg(y,a,b,s,reply=False,color=INK):
        x,u=xs[a],xs[b]
        edge(x,y,u,y,color,dash='6 4' if reply else 'none')
        center((x+u)/2,y-8,s,15,color,600)
    phase(181,'A   /   Validate ownership and persist the original')
    msg(253,0,1,'POST upload')
    msg(296,1,2,'Check limits')
    msg(339,1,4,'S3 PUT  ·  validated PDF bytes')
    msg(381,4,1,'S3 write result',True,TEAL)
    msg(420,1,0,'503 on failure',True,RED)
    text(265,415,'Stop here if the object write fails. No source has been queued.',15,RED)
    phase(444,'B   /   Publish the source and queue entry in one SQL transaction')
    rect(396,489,18,133,MINT,TEAL)
    msg(515,1,2,'Lock notebook')
    msg(558,1,2,'Insert source')
    msg(601,1,2,'Defer job')
    msg(643,2,1,'Commit',True,TEAL)
    msg(681,1,0,'201 processing',True,TEAL)
    for i,t in enumerate(['SELECT … FOR UPDATE','Recheck ownership and capacity','processing  ·  no active run yet','sources queue  /  source_{id} lock']):
        text(442,509+30*i,t,15,MUTED,500,mono=True)
    text(442,638,'If the transaction fails, roll back and attempt to',15,RED)
    text(442,660,'remove the uploaded object from storage.',15,RED)
    phase(703,'C   /   Process asynchronously under the per-source lock')
    msg(771,3,2,'Claim job')
    msg(811,3,4,'S3 GET')
    msg(851,4,3,'PDF bytes',True,TEAL)
    text(42,818,'Extract page text and coordinates. Use OCR for',16,MUTED)
    text(42,842,'scans. Keep sentence spans in each chunk.',16,MUTED)
    msg(893,3,4,'Gemini embed')
    msg(935,3,5,'Upsert points with new run ID')
    msg(977,3,2,'Guarded update')
    text(42,971,'Only publish if the source is not deleting.',16,BLUE,700)
    msg(1019,2,3,'Rows affected',True,TEAL)
    msg(1061,3,5,'Published → purge previous run',False,TEAL)
    msg(1103,3,5,'Delete won → purge new run',False,RED)
    text(42,1056,'One row updated  /  ready',16,TEAL,700)
    text(42,1098,'Zero rows updated  /  aborted',16,RED,700)
    edge(30,1126,970,1126,LINE,end=False)
    text(32,1153,'Solid arrows indicate calls. Dashed arrows indicate replies. The last two outcomes are alternatives.',16)
    text(32,1178,'Transient errors allow up to three attempts. A failed PDF reindex preserves the previous active run.',16)
    save('ingestion')


def evidence():
    start(3,'Retrieval, generation and refusal paths','Decision flow for notebook questions, including access checks, retrieval fallback, exam modes and numeric evidence checks.',1310)
    def decision(x,y,w,title):
        pts=f'{x-w} {y} {x} {y-40} {x+w} {y} {x} {y+40}'
        add(f'<polygon points="{pts}" stroke="{BLUE}" fill="{ICE}"/>')
        center(x,y+5,title,16,BLUE,700)
    def down(x,y,v,caption=''):
        edge(x,y,x,v,BLUE)
        if caption:
            text(x+10,(y+v)/2+5,caption,15,BLUE,700)
    def reject(x,y,label):
        edge(x,y,741,y,RED)
        center((x+741)/2,y-9,label,15,RED,700)
    node(30,128,370,'Authenticated question','POST /notebooks/{id}/query  ·  /stream')
    node(463,128,245,'Atomic quota check','PostgreSQL upsert',BLUE,ICE)
    edge(400,162,463,162)
    reject(708,162,'')
    node(741,128,227,'HTTP 429','Quota exhausted',RED,ROSE)
    line([(585,196),(585,218),(323,218),(323,242)],BLUE)
    node(104,242,438,'Verify notebook owner and intent','Select ready sources and active ingestion runs')
    reject(542,276,'Missing or foreign')
    node(741,242,227,'HTTP 404','Notebook unavailable',RED,ROSE)
    down(323,310,345)
    decision(323,385,168,'Active runs?')
    reject(491,385,'No')
    node(741,351,227,'Refuse','No searchable source',RED,ROSE)
    down(323,425,465,'Yes')
    node(104,465,438,'Close SQL session  →  embed query','Qdrant filter  /  user + notebook + active run IDs')
    edge(542,499,657,499,TEAL)
    center(599,488,'Empty',15,TEAL,700)
    node(657,465,311,'Source fallback','Recover passages from originals',TEAL,MINT)
    line([(812,533),(812,551),(323,551)],TEAL)
    down(323,533,580)
    decision(323,620,176,'Any passages?')
    reject(499,620,'No')
    node(741,586,227,'Refuse','No usable evidence',RED,ROSE)
    down(323,660,705,'Yes')
    decision(323,745,205,'Summary or 20 marks?')
    edge(528,745,657,745,BLUE)
    center(590,733,'Yes',15,BLUE,700)
    node(657,711,311,'Document order','Up to 12 of 25 by page or time',BLUE,ICE)
    down(323,785,825,'No')
    node(104,825,438,'BM25 + dense scores + FlashRank','20 candidates → 5 default or 8 for 10 marks')
    down(323,893,926)
    decision(323,966,183,'Enough support?')
    reject(506,966,'No')
    node(741,932,227,'Refuse','Weak or unrelated match',RED,ROSE)
    edge(312,915,334,915,WHITE,end=False,width=9)
    line([(812,779),(812,842),(614,842),(614,915),(70,915),(70,1030),(323,1030)],BLUE,dash='6 4')
    text(638,867,'Bypass ranking',15,BLUE,700)
    down(323,1006,1050,'Yes')
    node(104,1050,438,'Gemini prompt  /  history + source aliases','Resolve markers or extract a factual sentence')
    down(323,1118,1150)
    decision(323,1190,224,'Citations and figures valid?')
    reject(547,1190,'No')
    node(741,1156,227,'Refuse','No supported answer',RED,ROSE)
    down(323,1230,1270,'Yes')
    center(323,1290,'JSON or SSE  /  cited text + viewer locations',18,TEAL,700)
    text(614,1071,'Streaming can deliver partial text',16,MUTED)
    text(614,1094,'before final checks complete.',16,MUTED)
    save('evidence')


def schema():
    start(4,'Ownership, indexing and citation data','Selected SQL keys and fields, application-level references into vector storage, and the viewer contract.',1110)
    def entity(x,y,w,name,fields,external=False):
        color=TEAL if external else INK
        rect(x,y,w,44+len(fields)*25,WHITE,color)
        rect(x,y,w,36,color,color)
        text(x+13,y+24,name,17,WHITE,700,mono=True)
        for i,field in enumerate(fields):
            tag,_,value=field.partition(' ')
            text(x+12,y+59+i*25,tag,14,BLUE,700,mono=True)
            text(x+50,y+59+i*25,value,15,INK,mono=True)
    def relation(x,y,u,v,label,logical=False):
        color=TEAL if logical else INK
        edge(x,y,u,v,color,dash='5 4' if logical else 'none')
        center((x+u)/2,y-10,label,14,color,700)
    text(30,130,'POSTGRESQL    /    SELECTED COLUMNS',15,BLUE,700,mono=True)
    entity(30,154,245,'user',['PK id','UQ google_id','UQ email',' is_active'])
    entity(378,154,245,'notebook',['PK id','FK user_id',' title',' status'])
    entity(725,154,245,'message',['PK id','FK notebook_id',' role',' content',' citations_json'])
    relation(275,221,378,221,'1 : N')
    relation(623,221,725,221,'1 : N')
    entity(30,376,245,'userratelimit',['PK user_id',' window_start',' query_count'])
    edge(152,298,152,376,TEAL,dash='5 4')
    text(165,341,'0 or 1',15,TEAL,700)
    entity(378,376,245,'source',['PK id','FK notebook_id','FK user_id',' source_type',' storage_key_or_url',' active_ingest_run_id',' status',' reindexing',' error_code'])
    edge(500,298,500,376)
    text(513,330,'1 : N',15,INK,700)
    text(513,352,'Composite FK',15)
    entity(725,376,245,'reviewdeck',['PK id','FK notebook_id','FK user_id','FK source_0','FK source_1 … source_3',' version',' cards'])
    relation(623,512,725,512,'1–4 refs')
    entity(30,545,245,'searchhistory',['PK id','FK user_id','FK notebook_id',' query_text'])
    text(725,630,'The first source is required.',16)
    text(725,652,'Three more are optional.',16)
    text(725,674,'Deleting a source cascades',16)
    text(725,696,'to its review decks.',16)
    line([(500,645),(500,735),(174,735),(174,782)],TEAL,dash='6 4')
    text(198,723,'Match the active run ID',15,TEAL,700)
    text(525,743,'VECTOR PAYLOAD   /   API RESPONSE',15,TEAL,700,mono=True)
    entity(30,782,287,'Qdrant · ChunkPayload',[' chunk_id, source_id',' user_id, notebook_id',' ingest_run_id',' embedding_model',' text, sentences[]',' page_number',' start_seconds'],True)
    entity(392,782,253,'ResolvedCitation',[' marker_id',' source_id',' quote',' page_number',' bboxes[]',' start_seconds',' deep_link'],True)
    relation(317,882,392,882,'resolve',True)
    node(724,789,246,'PDF viewer','Page + highlight boxes',TEAL,MINT)
    node(724,920,246,'Video player','Timestamp + deep link',TEAL,MINT)
    line([(645,885),(682,885),(682,823),(724,823)],TEAL)
    line([(682,885),(682,954),(724,954)],TEAL)
    edge(30,1026,970,1026,LINE,end=False)
    text(30,1054,'PK  Primary key       FK  Foreign key       UQ  Unique value       Arrows show selected relationships.',16)
    text(30,1082,'Dashed links are resolved by application code. The source ownership constraint restricts notebook deletion.',16)
    save('schema')


if __name__ == '__main__':
    runtime()
    ingestion()
    evidence()
    schema()
