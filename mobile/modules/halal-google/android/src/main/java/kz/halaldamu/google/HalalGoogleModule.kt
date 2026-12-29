package kz.halaldamu.google

import androidx.credentials.CredentialManager
import androidx.credentials.CustomCredential
import androidx.credentials.GetCredentialRequest
import androidx.credentials.exceptions.GetCredentialCancellationException
import androidx.credentials.exceptions.GetCredentialException
import androidx.credentials.exceptions.GetCredentialProviderConfigurationException
import androidx.credentials.exceptions.GetCredentialUnsupportedException
import androidx.credentials.exceptions.NoCredentialException
import com.google.android.libraries.identity.googleid.GetSignInWithGoogleOption
import com.google.android.libraries.identity.googleid.GoogleIdTokenCredential
import com.google.android.libraries.identity.googleid.GoogleIdTokenParsingException
import expo.modules.kotlin.exception.CodedException
import expo.modules.kotlin.functions.Coroutine
import expo.modules.kotlin.modules.Module
import expo.modules.kotlin.modules.ModuleDefinition

private class GoogleException(code: String, cause: Throwable? = null) :
  CodedException("ERR_GOOGLE_$code", cause?.message ?: code, cause)

/** JS жағы: modules/halal-google/index.ts */
class HalalGoogleModule : Module() {
  override fun definition() = ModuleDefinition {
    Name("HalalGoogle")

    AsyncFunction("idToken") Coroutine { webClientId: String, nonce: String ->
      val activity = appContext.currentActivity ?: throw GoogleException("FAILED")
      val request = GetCredentialRequest.Builder()
        .addCredentialOption(GetSignInWithGoogleOption.Builder(webClientId).setNonce(nonce).build())
        .build()
      try {
        val credential = CredentialManager.create(activity).getCredential(activity, request).credential
        if (credential !is CustomCredential || credential.type != GoogleIdTokenCredential.TYPE_GOOGLE_ID_TOKEN_CREDENTIAL) throw GoogleException("FAILED")
        GoogleIdTokenCredential.createFrom(credential.data).idToken
      } catch (e: GetCredentialCancellationException) {
        // «[16] …» — клиент жапқан жоқ: Google Console баптауы (пакет, SHA-1, клиент ID) сәйкес емес
        throw GoogleException(if (e.message?.contains("[16]") == true) "FAILED" else "CANCELLED", e)
      } catch (e: NoCredentialException) {
        throw GoogleException("NO_ACCOUNT", e)
      } catch (e: GetCredentialProviderConfigurationException) {
        throw GoogleException("UNAVAILABLE", e)
      } catch (e: GetCredentialUnsupportedException) {
        throw GoogleException("UNAVAILABLE", e)
      } catch (e: GetCredentialException) {
        throw GoogleException("FAILED", e)
      } catch (e: GoogleIdTokenParsingException) {
        throw GoogleException("FAILED", e)
      }
    }
  }
}
