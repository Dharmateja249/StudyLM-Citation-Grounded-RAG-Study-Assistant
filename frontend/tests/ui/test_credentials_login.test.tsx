import React from 'react';
import { render, screen, fireEvent, waitFor, act } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { SignInModal } from '@/components/auth/SignInModal';
import { LoginOnboardingModal } from '@/components/onboarding/LoginOnboardingModal';
import { useAuthStore } from '@/stores/authStore';
import { useWorkspaceStore } from '@/stores/workspaceStore';
import { UserProfileResponse } from '@/types/api';

describe('User Credentials Sign-In & Onboarding Creation', () => {
  beforeEach(() => {
    useAuthStore.getState().reset();
    useWorkspaceStore.getState().reset();
    vi.clearAllMocks();
  });

  it('renders credentials form fields in SignInModal', () => {
    render(<SignInModal isOpen={true} onClose={vi.fn()} />);

    expect(screen.getByTestId('credentials-identifier-input')).toBeInTheDocument();
    expect(screen.getByTestId('credentials-password-input')).toBeInTheDocument();
    expect(screen.getByTestId('credentials-signin-btn')).toBeInTheDocument();
    expect(screen.getByTestId('google-signin-btn')).toBeInTheDocument();
    expect(screen.getByText(/Continue with Google/i)).toBeInTheDocument();
  });

  it('validates empty inputs on credentials submit', async () => {
    render(<SignInModal isOpen={true} onClose={vi.fn()} />);

    const submitBtn = screen.getByTestId('credentials-signin-btn');
    fireEvent.click(submitBtn);

    expect(await screen.findByRole('alert')).toHaveTextContent(/Please enter your username or email address/i);
  });

  it('triggers loginWithCredentials on submit and handles failure', async () => {
    const loginMock = vi.fn().mockResolvedValue(false);
    useAuthStore.setState({ loginWithCredentials: loginMock, authError: 'Invalid credentials (HTTP 401)' });

    render(<SignInModal isOpen={true} onClose={vi.fn()} />);

    fireEvent.change(screen.getByTestId('credentials-identifier-input'), {
      target: { value: 'dharm_user' },
    });
    fireEvent.change(screen.getByTestId('credentials-password-input'), {
      target: { value: 'wrong_password' },
    });

    fireEvent.click(screen.getByTestId('credentials-signin-btn'));

    await waitFor(() => {
      expect(loginMock).toHaveBeenCalledWith('dharm_user', 'wrong_password');
    });

    expect(await screen.findByRole('alert')).toHaveTextContent(/Invalid credentials/i);
  });

  it('triggers loginWithCredentials and handles success', async () => {
    const loginMock = vi.fn().mockImplementation(async () => {
      useAuthStore.setState({
        isAuthenticated: true,
        user: {
          id: 'usr-1',
          email: 'dharm@example.com',
          name: 'Dharm',
          is_active: true,
          has_credentials: true,
          username: 'dharm_user',
          created_at: new Date().toISOString(),
        },
      });
      return true;
    });

    const onClose = vi.fn();
    const onSuccess = vi.fn();
    useAuthStore.setState({ loginWithCredentials: loginMock });

    render(<SignInModal isOpen={true} onClose={onClose} onSuccess={onSuccess} />);

    fireEvent.change(screen.getByTestId('credentials-identifier-input'), {
      target: { value: 'dharm_user' },
    });
    fireEvent.change(screen.getByTestId('credentials-password-input'), {
      target: { value: 'valid_password_123' },
    });

    fireEvent.click(screen.getByTestId('credentials-signin-btn'));

    await waitFor(() => {
      expect(loginMock).toHaveBeenCalledWith('dharm_user', 'valid_password_123');
      expect(onClose).toHaveBeenCalled();
      expect(onSuccess).toHaveBeenCalled();
    });
  });

  it('shows credentials setup step in LoginOnboardingModal for user without credentials', async () => {
    const mockUser: UserProfileResponse = {
      id: 'usr-google-1',
      email: 'newuser@google.com',
      name: 'New Google User',
      is_active: true,
      has_credentials: false,
      created_at: new Date().toISOString(),
    };
    useAuthStore.setState({ user: mockUser, isAuthenticated: true });

    render(<LoginOnboardingModal isOpen={true} initialNotebooks={[]} />);

    expect(screen.getByText(/Create Your Login Credentials/i)).toBeInTheDocument();
    expect(screen.getByTestId('onboarding-username-input')).toBeInTheDocument();
    expect(screen.getByTestId('onboarding-password-input')).toBeInTheDocument();
    expect(screen.getByTestId('onboarding-confirm-password-input')).toBeInTheDocument();
    expect(screen.getByTestId('onboarding-credentials-submit-btn')).toBeInTheDocument();
  });

  it('saves credentials and advances onboarding to notebook creation', async () => {
    const mockUser: UserProfileResponse = {
      id: 'usr-google-1',
      email: 'newuser@google.com',
      name: 'New Google User',
      is_active: true,
      has_credentials: false,
      created_at: new Date().toISOString(),
    };
    const setCredentialsMock = vi.fn().mockImplementation(async (uname: string) => {
      useAuthStore.setState({
        user: { ...mockUser, has_credentials: true, username: uname },
      });
      return true;
    });

    useAuthStore.setState({
      user: mockUser,
      isAuthenticated: true,
      setCredentials: setCredentialsMock,
    });

    render(<LoginOnboardingModal isOpen={true} initialNotebooks={[]} />);

    fireEvent.change(screen.getByTestId('onboarding-username-input'), {
      target: { value: 'dharm_scholar' },
    });
    fireEvent.change(screen.getByTestId('onboarding-password-input'), {
      target: { value: 'securePass123' },
    });
    fireEvent.change(screen.getByTestId('onboarding-confirm-password-input'), {
      target: { value: 'securePass123' },
    });

    fireEvent.click(screen.getByTestId('onboarding-credentials-submit-btn'));

    await waitFor(() => {
      expect(setCredentialsMock).toHaveBeenCalledWith('dharm_scholar', 'securePass123');
    });

    // Successfully transitioned to notebook creation step
    expect(await screen.findByText(/Create a new notebook/i)).toBeInTheDocument();
  });
});
