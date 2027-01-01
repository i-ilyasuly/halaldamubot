import React from 'react';
import { Platform } from 'react-native';
import { Redirect } from 'expo-router';
import { useAuth } from '../src/auth/authStore';

export default function Index() {
  const auth = useAuth();
  if (!auth.ready) return null;
  const forceLogin = Platform.OS === 'web' && typeof window !== 'undefined' && new URLSearchParams(window.location.search).get('login') === '1';
  if (!auth.user && (Platform.OS !== 'web' || forceLogin)) return <Redirect href="/login" />;
  return <Redirect href="/chat" />;
}
