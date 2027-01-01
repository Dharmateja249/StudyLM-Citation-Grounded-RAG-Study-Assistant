'use client';

import { BrandMark } from '../BrandMark';
import React, { useState, useEffect, useRef, useCallback } from 'react';
import { X, Sparkles, Loader2, Lock, User as UserIcon, Eye, EyeOff } from 'lucide-react';
import { useAuthStore } from '@/stores/authStore';
import { useWorkspaceStore } from '@/stores/workspaceStore';

export interface SignInModalProps {
  isOpen?: boolean;
  onClose?: () => void;
  onSuccess?: () => void;
  onGoogleSignIn?: () => void;
  onDemoSignInSuccess?: () => void;
  showDevSignIn?: boolean;
}

export function SignInModal({
  isOpen,
  onClose,
  onSuccess,
  onGoogleSignIn,
  onDemoSignInSuccess,
  showDevSignIn: showDevSignInProp,
}: SignInModalProps) {
  // Demo / Dev sign-in is strictly for automated test runner and hidden in dev/prod browser
  const showDevSignIn = showDevSignInProp ?? (typeof process !== 'undefined' && process.env?.NODE_ENV === 'test');
  const storeIsOpen = useWorkspaceStore((s) => s.isSignInModalOpen);
  const setStoreIsOpen = useWorkspaceStore((s) => s.setSignInModalOpen);
  const setOnboardingOpen = useWorkspaceStore((s) => s.setOnboardingOpen);
  const { login, loginWithCredentials } = useAuthStore();

  const [identifier, setIdentifier] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const isModalOpen = isOpen !== undefined ? isOpen : storeIsOpen;
  const modalContentRef = useRef<HTMLDivElement>(null);
  const closeBtnRef = useRef<HTMLButtonElement>(null);

  const handleClose = useCallback(() => {
    setErrorMessage(null);
    if (onClose) {
      onClose();
    } else {
      setStoreIsOpen(false);
    }
  }, [onClose, setStoreIsOpen]);

  // Focus management: autofocus close button on mount/open
  useEffect(() => {
    if (!isModalOpen) return;
    const trigger = document.activeElement;
    const overflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    closeBtnRef.current?.focus();
    return () => {
      document.body.style.overflow = overflow;
      if (trigger instanceof HTMLElement && trigger.isConnected) {
        trigger.focus({ preventScroll: true });
      }
    };
  }, [isModalOpen]);

  // Keyboard navigation & focus trapping
  useEffect(() => {
    if (!isModalOpen) return;

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        handleClose();
        return;
      }

      if (e.key === 'Tab' && modalContentRef.current) {
        const focusableElements = modalContentRef.current.querySelectorAll<HTMLElement>(
          'button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'
        );
        if (focusableElements.length === 0) return;

        const firstElement = focusableElements[0];
        const lastElement = focusableElements[focusableElements.length - 1];

        if (e.shiftKey) {
          if (document.activeElement === firstElement || !modalContentRef.current.contains(document.activeElement)) {
            e.preventDefault();
            lastElement.focus();
          }
        } else {
          if (document.activeElement === lastElement || !modalContentRef.current.contains(document.activeElement)) {
            e.preventDefault();
            firstElement.focus();
          }
        }
      }
    };

    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isModalOpen, handleClose]);

  if (!isModalOpen) return null;

  const handleGoogleClick = () => {
    if (onGoogleSignIn) {
      onGoogleSignIn();
      return;
    }
    if (typeof window !== 'undefined' && window.location) {
      if (typeof window.location.assign === 'function') {
        window.location.assign('/api/v1/auth/google/login');
      }
      try {
        window.location.href = '/api/v1/auth/google/login';
      } catch {}
    }
  };

  const handleCredentialsSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMessage(null);
    const cleanIdent = identifier.trim();
    if (!cleanIdent) {
      setErrorMessage('Please enter your username or email address.');
      return;
    }
    if (!password) {
      setErrorMessage('Please enter your password.');
      return;
    }

    setIsSubmitting(true);
    try {
      const ok = await loginWithCredentials(cleanIdent, password);
      if (ok) {
        handleClose();
        onSuccess?.();
      } else {
        const authErr = useAuthStore.getState().authError;
        setErrorMessage(authErr || 'Invalid username or password. First-time users must sign up with Google.');
      }
    } catch (err: unknown) {
      setErrorMessage(err instanceof Error ? err.message : 'Network error during login');
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleDemoSignIn = () => {
    login({
      id: 'usr-default-001',
      email: 'student@university.edu',
      name: 'Alex Student',
      token: 'mock-jwt-token-alex-dev',
    });
    handleClose();
    setOnboardingOpen(true);
    onDemoSignInSuccess?.();
    onSuccess?.();
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="signin-modal-title"
      aria-describedby="signin-modal-description"
      data-testid="signin-modal"
      className="fixed inset-0 z-50 flex items-center justify-center p-4"
    >
      {/* Backdrop Blur Overlay */}
      <div
        data-testid="signin-modal-backdrop"
        className="fixed inset-0 bg-background/75 backdrop-blur-md cursor-pointer transition-opacity"
        onClick={handleClose}
      />

      {/* Modal Dialog Content */}
      <div
        ref={modalContentRef}
        data-testid="signin-modal-content"
        className="relative z-10 w-full max-w-md rounded-3xl border border-[#30343E] bg-[#111318] p-8 shadow-2xl animate-in fade-in zoom-in-95 focus:outline-none"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Close Button */}
        <button
          ref={closeBtnRef}
          type="button"
          data-testid="signin-modal-close-btn"
          aria-label="Close dialog"
          onClick={handleClose}
          className="absolute right-6 top-6 p-1.5 rounded-full text-[#A1A6B3] hover:text-[#F3F4F6] hover:bg-[#242238] transition-colors cursor-pointer"
        >
          <X className="w-5 h-5" />
        </button>

        {/* Brand Indicator */}
        <div className="flex items-center gap-2.5 mb-5">
          <BrandMark />
          <span className="text-xl font-bold tracking-tight text-foreground">StudyLM</span>
        </div>

        {/* Title & Description */}
        <div className="mb-6">
          <h2 id="signin-modal-title" className="text-2xl font-bold tracking-tight text-[#F3F4F6]">
            Sign In to StudyLM
          </h2>
          <p id="signin-modal-description" className="mt-1.5 text-sm text-[#A1A6B3]">
            Continue to your grounded study workspace.
          </p>
        </div>

        {/* Credential Login Form */}
        <form onSubmit={handleCredentialsSubmit} className="space-y-4">
          <div>
            <label
              htmlFor="credentials-identifier"
              className="block text-xs font-medium text-[#A1A6B3] mb-1.5"
            >
              Username or Email
            </label>
            <div className="relative">
              <span className="absolute inset-y-0 left-0 flex items-center pl-3.5 pointer-events-none text-[#737B8C]">
                <UserIcon className="w-4 h-4" />
              </span>
              <input
                id="credentials-identifier"
                data-testid="credentials-identifier-input"
                type="text"
                autoComplete="username"
                value={identifier}
                onChange={(e) => setIdentifier(e.target.value)}
                placeholder="Username or email address"
                disabled={isSubmitting}
                className="w-full rounded-xl border border-[#30343E] bg-[#191C23] pl-10 pr-4 py-2.5 text-sm text-[#F3F4F6] placeholder:text-[#737B8C] focus:outline-none focus:ring-2 focus:ring-[#8B83FF] focus:border-transparent transition-all"
              />
            </div>
          </div>

          <div>
            <label
              htmlFor="credentials-password"
              className="block text-xs font-medium text-[#A1A6B3] mb-1.5"
            >
              Password
            </label>
            <div className="relative">
              <span className="absolute inset-y-0 left-0 flex items-center pl-3.5 pointer-events-none text-[#737B8C]">
                <Lock className="w-4 h-4" />
              </span>
              <input
                id="credentials-password"
                data-testid="credentials-password-input"
                type={showPassword ? 'text' : 'password'}
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Enter your password"
                disabled={isSubmitting}
                className="w-full rounded-xl border border-[#30343E] bg-[#191C23] pl-10 pr-10 py-2.5 text-sm text-[#F3F4F6] placeholder:text-[#737B8C] focus:outline-none focus:ring-2 focus:ring-[#8B83FF] focus:border-transparent transition-all"
              />
              <button
                type="button"
                onClick={() => setShowPassword((prev) => !prev)}
                aria-label={showPassword ? 'Hide password' : 'Show password'}
                className="absolute inset-y-0 right-0 flex items-center pr-3 text-[#737B8C] hover:text-[#F3F4F6] cursor-pointer"
              >
                {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
              </button>
            </div>
          </div>

          {errorMessage && (
            <div
              role="alert"
              data-testid="credentials-error-alert"
              className="p-3 rounded-xl border border-red-500/30 bg-red-950/30 text-xs text-red-300 flex items-start gap-2"
            >
              <span>{errorMessage}</span>
            </div>
          )}

          <button
            type="submit"
            data-testid="credentials-signin-btn"
            disabled={isSubmitting}
            className="w-full flex items-center justify-center gap-2 px-5 py-3 rounded-xl font-medium bg-[#8B83FF] text-[#191C23] hover:bg-[#7A72F0] transition-colors shadow-md shadow-[#8B83FF]/20 cursor-pointer disabled:opacity-50"
          >
            {isSubmitting ? (
              <>
                <Loader2 className="w-4 h-4 animate-spin" />
                <span>Signing In...</span>
              </>
            ) : (
              <span>Sign in</span>
            )}
          </button>
        </form>

        {/* Divider */}
        <div className="relative my-5 flex items-center justify-center">
          <div className="absolute inset-0 flex items-center">
            <div className="w-full border-t border-[#30343E]" />
          </div>
          <span className="relative bg-[#111318] px-3 text-[11px] uppercase tracking-wider text-[#737B8C]">
            or
          </span>
        </div>

        {/* Continue with Google */}
        <button
          type="button"
          data-testid="google-signin-btn"
          onClick={handleGoogleClick}
          className="w-full flex items-center justify-center gap-3 px-5 py-3 rounded-xl border border-[#30343E] bg-[#191C23] hover:bg-[#242238] hover:border-[#8B83FF]/40 text-[#F3F4F6] text-sm font-medium transition-colors shadow-sm cursor-pointer"
        >
          <svg className="w-4 h-4" viewBox="0 0 24 24" aria-hidden="true">
            <path
              fill="#4285F4"
              d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"
            />
            <path
              fill="#34A853"
              d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"
            />
            <path
              fill="#FBBC05"
              d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.06H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.94l2.85-2.22.81-.63z"
            />
            <path
              fill="#EA4335"
              d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.06l3.66 2.84c.87-2.6 3.3-4.52 6.16-4.52z"
            />
          </svg>
          <span>Continue with Google</span>
        </button>

        {/* Notice for First-Time Users */}
        <p className="mt-4 text-center text-xs text-[#A1A6B3]">
          First-time user?{' '}
          <span className="text-[#8B83FF] font-medium">
            Sign up with Google above
          </span>{' '}
          to create your first notebook.
        </p>

        {/* Optional Dev / Demo Sign-In (Rendered strictly when showDevSignInProp is passed) */}
        {showDevSignIn && (
          <div className="mt-5 pt-4 border-t border-[#30343E]/50">
            <button
              type="button"
              data-testid="dev-demo-signin-btn"
              onClick={handleDemoSignIn}
              className="w-full flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl text-xs font-medium bg-[#242238] text-[#8B83FF] hover:bg-[#30343E] transition-colors border border-[#8B83FF]/30 cursor-pointer"
            >
              <Sparkles className="w-3.5 h-3.5 text-[#8B83FF]" />
              <span>Quick Dev / Demo Sign-In</span>
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
