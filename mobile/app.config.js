// app.json үстіне құрастыру кезіндегі мәндерді қосады. Google Maps кілті кодқа ЖАЗЫЛМАЙДЫ:
// ол GOOGLE_MAPS_ANDROID_KEY орта айнымалысынан оқылады (Cloud Build оны Secret Manager-ден береді).
module.exports = ({ config }) => {
  const key = process.env.GOOGLE_MAPS_ANDROID_KEY || '';
  return {
    ...config,
    plugins: [
      ...(config.plugins || []),
      ['react-native-maps', key ? { androidGoogleMapsApiKey: key } : {}],
    ],
    // Кілт жоқ құрастыруда қосымша стильдендірілген картаны көрсетеді (кілтсіз Google картасы құлайды).
    extra: { ...(config.extra || {}), hasMapsKey: !!key },
  };
};
