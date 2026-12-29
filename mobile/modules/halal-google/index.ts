// Google арқылы кіру терезесі: Android Credential Manager (android/…/HalalGoogleModule.kt).
// iOS пен вебте жоқ (null қайтады).
import { requireOptionalNativeModule } from 'expo';

export interface HalalGoogle {
  /** Google терезесін ашады, ID токенін (JWT) қайтарады. Қате коды: ERR_GOOGLE_CANCELLED | NO_ACCOUNT | UNAVAILABLE | FAILED */
  idToken(webClientId: string, nonce: string): Promise<string>;
}

export const nativeGoogle = requireOptionalNativeModule<HalalGoogle>('HalalGoogle');
