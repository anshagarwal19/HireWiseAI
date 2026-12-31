import React from 'react';
import Layout from './Layout';
import { AuthProvider, useAuth } from '../auth/AuthContext';
import Login from '../pages/Login';

function AuthenticatedApp() {
  const { isLoading, session } = useAuth();

  if (isLoading) {
    return (
      <main className="min-h-screen bg-canvas flex items-center justify-center text-muted">
        Restoring secure session…
      </main>
    );
  }

  return session ? <Layout /> : <Login />;
}

function App() {
  return (
    <AuthProvider>
      <AuthenticatedApp />
    </AuthProvider>
  );
}

export default App;
