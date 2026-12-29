import { Platform } from 'react-native';
import AsyncStorage from '@react-native-async-storage/async-storage';
import * as SecureStore from 'expo-secure-store';

// Токендер телефонда шифрланған SecureStore-да сақталады; вебте не жүйе рұқсат бермесе — AsyncStorage.
export const secureStorage = {
  async get(key: string): Promise<string | null> {
    if (Platform.OS !== 'web') {
      try {
        return await SecureStore.getItemAsync(key);
      } catch { /* төмендегі қосалқы сақтау орнына өтеді */ }
    }
    return AsyncStorage.getItem(key).catch(() => null);
  },
  async set(key: string, value: string): Promise<void> {
    if (Platform.OS !== 'web') {
      try {
        await SecureStore.setItemAsync(key, value);
        return;
      } catch { /* қосалқы сақтау орнына өтеді */ }
    }
    await AsyncStorage.setItem(key, value).catch(() => {});
  },
  async remove(key: string): Promise<void> {
    if (Platform.OS !== 'web') {
      try {
        await SecureStore.deleteItemAsync(key);
      } catch { /* жалғастырамыз */ }
    }
    await AsyncStorage.removeItem(key).catch(() => {});
  },
};
