// Google Sans (Патша 2026-12-26: Source Serif 4 орнына, Gemini чатының қаріпі). SIL OFL 1.1, қазақ әріптерінің бәрі бар.
// Файлдар кішірейтілген (tools/fonts/subset.py). Қаріп ауысса, ойлану жазуының әріп ендері де қайта алынады: tools/thinking/README.md.
export const fontAssets = {
  GoogleSans_400Regular: require('../../assets/fonts/GoogleSans_400Regular.ttf'),
  GoogleSans_500Medium: require('../../assets/fonts/GoogleSans_500Medium.ttf'),
  GoogleSans_600SemiBold: require('../../assets/fonts/GoogleSans_600SemiBold.ttf'),
  GoogleSans_700Bold: require('../../assets/fonts/GoogleSans_700Bold.ttf'),
  // Мәтін ішіндегі мәртебе және семантикалық Iconsax белгілері: tools/icons/iconsax.py жасайды.
  MarksCert: require('../../assets/fonts/MarksCert.ttf'),
  MarksFood: require('../../assets/fonts/MarksFood.ttf'),
  MarksRich: require('../../assets/fonts/MarksRich.ttf'),
};
export const font = { regular: 'GoogleSans_400Regular', medium: 'GoogleSans_500Medium', semibold: 'GoogleSans_600SemiBold', bold: 'GoogleSans_700Bold' } as const;
