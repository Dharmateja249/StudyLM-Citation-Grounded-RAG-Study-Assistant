'use client';

import React, { useState, useEffect } from 'react';
import { useAuthStore } from '@/stores/authStore';
import { NotebookDashboard } from '@/components/NotebookDashboard';
import { navigateTo, useWorkspaceStore } from '@/stores/workspaceStore';
import { WorkspaceShell } from '@/components/layout/WorkspaceShell';
import { LandingPage } from '@/components/landing/LandingPage';
import { SignInModal } from '@/components/auth/SignInModal';
import { LoginOnboardingModal } from '@/components/onboarding/LoginOnboardingModal';
import { apiClient } from '@/lib/api/client';

export default function Home() {
  const [isMounted, setIsMounted] = useState(false);
  const { isAuthenticated, user, setSession } = useAuthStore();
  const {
    isSignInModalOpen,
    setSignInModalOpen,
    isOnboardingOpen,
    setOnboardingOpen,
    currentView,
    setCurrentView,
  } = useWorkspaceStore();

  useEffect(() => {
    setIsMounted(true);

    if (typeof window !== 'undefined') {
      const params = new URLSearchParams(window.location.search);
      const completed = params.get('oauth') === 'complete';
      const viewParam = params.get('view');

      if (completed) {
        window.history.replaceState({}, '', window.location.pathname);
        // Only persist a public marker. The session token stays in an HttpOnly cookie.
        useAuthStore.getState().setToken('cookie-session');
        apiClient.getProfile().then((profile) => {
          setSession('cookie-session', profile);
          navigateTo('notebooks');
          if (!profile.has_credentials) setOnboardingOpen(true);
        }).catch(() => {
          useAuthStore.getState().handleExpiredSession();
          setSignInModalOpen(true);
        });
      } else if (viewParam === 'landing' || viewParam === 'home') {
        setCurrentView('landing');
      } else if (viewParam === 'workspace' || viewParam === 'notebooks') {
        setCurrentView(useAuthStore.getState().isAuthenticated ? viewParam : 'landing');
      }

      // Always keep stored user profile (has_credentials, username) synchronized with backend
      const existingToken = useAuthStore.getState().token;
      if (!completed && existingToken) {
        apiClient.getProfile().then((profile) => {
          if (useAuthStore.getState().token === existingToken) setSession(existingToken, profile);
        }).catch(() => {});
      }

      const handlePopState = () => {
        const currentParams = new URLSearchParams(window.location.search);
        const v = currentParams.get('view');
        if (v === 'landing' || v === 'home') {
          setCurrentView('landing');
        } else if (v === 'workspace' || v === 'notebooks') {
          setCurrentView(useAuthStore.getState().isAuthenticated ? v : 'landing');
        } else {
          setCurrentView(null);
        }
      };

      window.addEventListener('popstate', handlePopState);
      return () => window.removeEventListener('popstate', handlePopState);
    }
  }, [setSession, setCurrentView, setOnboardingOpen, setSignInModalOpen]);

  // Respect currentView selection; if explicitly 'landing', always show landing page regardless of auth status
  const isLandingView =
    !isMounted ||
    currentView === 'landing' ||
    (!isAuthenticated && currentView !== 'workspace');

  const handleOpenWorkspace = () => navigateTo('workspace');
  const handleSignInClick = () => setSignInModalOpen(true);
  const handleGetStarted = () => {
    if (isAuthenticated) navigateTo('notebooks');
    else handleSignInClick();
  };

  return (
    <>
      {isLandingView ? (
        <LandingPage
          isAuthenticated={isMounted ? isAuthenticated : false}
          userEmail={isMounted ? user?.email : undefined}
          onOpenWorkspace={handleOpenWorkspace}
          onSignInClick={handleSignInClick}
          onGetStarted={handleGetStarted}
          onExploreDemo={handleOpenWorkspace}
        />
      ) : currentView === 'notebooks' ? (
        <NotebookDashboard
          key={user?.id}
          onHome={() => navigateTo('landing')}
          onOpen={id => {
            useWorkspaceStore.getState().setActiveNotebookId(id);
            handleOpenWorkspace();
          }}
        />
      ) : (
        <WorkspaceShell />
      )}

      {/* Phase 3 Auth & Onboarding Modals */}
      <SignInModal
        isOpen={isSignInModalOpen}
        onClose={() => setSignInModalOpen(false)}
        onSuccess={() => {
          setSignInModalOpen(false);
          navigateTo('notebooks');
        }}
        onDemoSignInSuccess={() => {
          setSignInModalOpen(false);
          setOnboardingOpen(true);
        }}
      />
      <LoginOnboardingModal
        isOpen={isOnboardingOpen}
        onClose={() => setOnboardingOpen(false)}
        onComplete={() => {
          setOnboardingOpen(false);
          navigateTo('notebooks');
        }}
      />
    </>
  );
}
