import React from 'react';
import { Redirect } from 'expo-router';
import { useAuth } from '../src/auth/authStore';

export default function Index() {
  const auth = useAuth();
  if (!auth.ready) return null;
  if (!auth.user && !auth.skipped) return <Redirect href="/login" />;
  return <Redirect href="/chat" />;
}
