import { SourceSerif4_400Regular } from '@expo-google-fonts/source-serif-4/400Regular';
import { SourceSerif4_500Medium } from '@expo-google-fonts/source-serif-4/500Medium';
import { SourceSerif4_600SemiBold } from '@expo-google-fonts/source-serif-4/600SemiBold';
import { SourceSerif4_700Bold } from '@expo-google-fonts/source-serif-4/700Bold';

// Source Serif 4: классикалық кітап қаріпі, қазақ әріптерінің бәрі бар (Патша 2026-12-24: Inter-ді классикалық қаріпке ауыстыру).
// Қаріп ауысса, ойлану жазуының әріп ендері де қайта алынады: tools/thinking/README.md.
export const fontAssets = { SourceSerif4_400Regular, SourceSerif4_500Medium, SourceSerif4_600SemiBold, SourceSerif4_700Bold };
export const font = { regular: 'SourceSerif4_400Regular', medium: 'SourceSerif4_500Medium', semibold: 'SourceSerif4_600SemiBold', bold: 'SourceSerif4_700Bold' } as const;
