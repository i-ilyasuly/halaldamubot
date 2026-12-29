// app.json үстіне құрастыру кезіндегі мәндерді қосады. Google Maps кілті кодқа ЖАЗЫЛМАЙДЫ:
// ол GOOGLE_MAPS_ANDROID_KEY орта айнымалысынан оқылады (Cloud Build оны Secret Manager-ден береді).
module.exports = ({ config }) => {
  const key = process.env.GOOGLE_MAPS_ANDROID_KEY || '';
  const tgHost = (process.env.TELEGRAM_LOGIN_HOST || '').trim();
  const tgFilters = tgHost
    ? [{
        action: 'VIEW',
        autoVerify: true,
        data: [{ scheme: 'https', host: tgHost, pathPrefix: '/tglogin' }],
        category: ['BROWSABLE', 'DEFAULT'],
      }]
    : [];
  return {
    ...config,
    android: {
      ...(config.android || {}),
      intentFilters: [...(config.android?.intentFilters || []), ...tgFilters],
    },
    plugins: [
      ...(config.plugins || []),
      ['react-native-maps', key ? { androidGoogleMapsApiKey: key } : {}],
    ],
    // Кілт жоқ құрастыруда қосымша стильдендірілген картаны көрсетеді (кілтсіз Google картасы құлайды).
    extra: { ...(config.extra || {}), hasMapsKey: !!key, tgLoginHost: tgHost || null },
  };
};
