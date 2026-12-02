'use client';

import React, { useState, useEffect } from 'react';
import { X, KeyRound, User as UserIcon, Lock, Check, Loader2, Eye, EyeOff, CheckCircle2 } from 'lucide-react';
import { useAuthStore } from '@/stores/authStore';

export interface AccountCredentialsModalProps {
  isOpen: boolean;
  onClose: () => void;
}

export function AccountCredentialsModal({ isOpen, onClose }: AccountCredentialsModalProps) {
  const { user, setCredentials } = useAuthStore();
  const [username, setUsername] = useState(user?.username || '');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  useEffect(() => {
    if (isOpen) {
      setUsername(user?.username || '');
      setPassword('');
      setConfirmPassword('');
      setErrorMsg(null);
      setSuccessMsg(null);
    }
  }, [isOpen, user?.username]);

  if (!isOpen) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setSuccessMsg(null);

    const cleanUser = username.trim().toLowerCase();
    if (!cleanUser) {
      setErrorMsg('Please enter a username.');
      return;
    }
    if (!/^[a-zA-Z0-9_.-]{3,30}$/.test(cleanUser)) {
      setErrorMsg('Username must be 3-30 characters (letters, numbers, dots, hyphens or underscores).');
      return;
    }
    if (!password || password.length < 6) {
      setErrorMsg('Password must be at least 6 characters.');
      return;
    }
    if (password !== confirmPassword) {
      setErrorMsg('Passwords do not match.');
      return;
    }

    setIsSubmitting(true);
    try {
      const ok = await setCredentials(cleanUser, password);
      if (ok) {
        setSuccessMsg(`Saved! You can now sign in with "${cleanUser}" or "${user?.email}".`);
        setPassword('');
        setConfirmPassword('');
      } else {
        setErrorMsg(useAuthStore.getState().authError || 'Could not save credentials.');
      }
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : 'Error saving credentials.');
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="account-creds-title"
      data-testid="account-credentials-modal"
      className="fixed inset-0 z-50 flex items-center justify-center p-4"
    >
      <div
        className="fixed inset-0 bg-[#111318]/90 backdrop-blur-md cursor-pointer"
        onClick={onClose}
      />
      <div
        className="relative z-10 w-full max-w-md rounded-3xl border border-[#30343E] bg-[#111318] p-7 shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <button
          type="button"
          onClick={onClose}
          aria-label="Close dialog"
          className="absolute right-5 top-5 p-1.5 rounded-full text-[#A1A6B3] hover:text-[#F3F4F6] hover:bg-[#242238] transition-colors cursor-pointer"
        >
          <X className="w-5 h-5" />
        </button>

        <div className="flex items-center gap-2 mb-3">
          <KeyRound className="w-4 h-4 text-[#8B83FF]" />
          <span className="text-xs font-semibold tracking-wider text-[#8B83FF] uppercase">
            Login Credentials
          </span>
        </div>

        <h2 id="account-creds-title" className="text-xl font-bold text-[#F3F4F6]">
          {user?.has_credentials ? 'Update Login Credentials' : 'Set Username & Password'}
        </h2>
        <p className="mt-1.5 text-xs text-[#A1A6B3]">
          {user?.has_credentials
            ? `Currently configured for username "${user.username}". Update below to change your username or password.`
            : 'No password is saved on this account yet. Create a username and password to sign in without Google.'}
        </p>

        <form onSubmit={handleSubmit} className="mt-5 space-y-4">
          <div>
            <label htmlFor="account-cred-username" className="block text-xs font-medium text-[#A1A6B3] mb-1.5">
              Username
            </label>
            <div className="relative">
              <span className="absolute inset-y-0 left-0 flex items-center pl-3.5 pointer-events-none text-[#737B8C]">
                <UserIcon className="w-4 h-4" />
              </span>
              <input
                id="account-cred-username"
                data-testid="account-cred-username-input"
                type="text"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="e.g. alex_scholar"
                disabled={isSubmitting}
                className="w-full rounded-xl border border-[#30343E] bg-[#191C23] pl-10 pr-4 py-2.5 text-sm text-[#F3F4F6] placeholder:text-[#737B8C] focus:outline-none focus:ring-2 focus:ring-[#8B83FF]"
              />
            </div>
          </div>

          <div>
            <label htmlFor="account-cred-password" className="block text-xs font-medium text-[#A1A6B3] mb-1.5">
              New Password (min 6 characters)
            </label>
            <div className="relative">
              <span className="absolute inset-y-0 left-0 flex items-center pl-3.5 pointer-events-none text-[#737B8C]">
                <Lock className="w-4 h-4" />
              </span>
              <input
                id="account-cred-password"
                data-testid="account-cred-password-input"
                type={showPassword ? 'text' : 'password'}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Enter password"
                disabled={isSubmitting}
                className="w-full rounded-xl border border-[#30343E] bg-[#191C23] pl-10 pr-10 py-2.5 text-sm text-[#F3F4F6] placeholder:text-[#737B8C] focus:outline-none focus:ring-2 focus:ring-[#8B83FF]"
              />
              <button
                type="button"
                onClick={() => setShowPassword((p) => !p)}
                aria-label={showPassword ? 'Hide password' : 'Show password'}
                className="absolute inset-y-0 right-0 flex items-center pr-3 text-[#737B8C] hover:text-[#F3F4F6] cursor-pointer"
              >
                {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
              </button>
            </div>
          </div>

          <div>
            <label htmlFor="account-cred-confirm" className="block text-xs font-medium text-[#A1A6B3] mb-1.5">
              Confirm Password
            </label>
            <div className="relative">
              <span className="absolute inset-y-0 left-0 flex items-center pl-3.5 pointer-events-none text-[#737B8C]">
                <Check className="w-4 h-4" />
              </span>
              <input
                id="account-cred-confirm"
                data-testid="account-cred-confirm-input"
                type={showConfirmPassword ? 'text' : 'password'}
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                placeholder="Confirm password"
                disabled={isSubmitting}
                className="w-full rounded-xl border border-[#30343E] bg-[#191C23] pl-10 pr-10 py-2.5 text-sm text-[#F3F4F6] placeholder:text-[#737B8C] focus:outline-none focus:ring-2 focus:ring-[#8B83FF]"
              />
              <button
                type="button"
                onClick={() => setShowConfirmPassword((p) => !p)}
                aria-label={showConfirmPassword ? 'Hide password' : 'Show password'}
                className="absolute inset-y-0 right-0 flex items-center pr-3 text-[#737B8C] hover:text-[#F3F4F6] cursor-pointer"
              >
                {showConfirmPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
              </button>
            </div>
          </div>

          {errorMsg && (
            <div role="alert" className="p-3 rounded-xl border border-red-500/30 bg-red-950/30 text-xs text-red-300">
              {errorMsg}
            </div>
          )}

          {successMsg && (
            <div className="p-3 rounded-xl border border-emerald-500/30 bg-emerald-950/30 text-xs text-emerald-300 flex items-center gap-2">
              <CheckCircle2 className="w-4 h-4 shrink-0" />
              <span>{successMsg}</span>
            </div>
          )}

          <div className="pt-1 flex justify-end gap-2">
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2.5 rounded-xl text-xs font-medium text-[#A1A6B3] hover:text-[#F3F4F6] hover:bg-[#191C23] transition-colors cursor-pointer"
            >
              Close
            </button>
            <button
              type="submit"
              data-testid="account-cred-submit-btn"
              disabled={isSubmitting}
              className="flex items-center gap-2 px-5 py-2.5 rounded-xl text-xs font-semibold bg-[#8B83FF] text-[#191C23] hover:bg-[#7A72F0] transition-colors disabled:opacity-50 cursor-pointer"
            >
              {isSubmitting ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" />
                  <span>Saving...</span>
                </>
              ) : (
                <span>Save Credentials</span>
              )}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
