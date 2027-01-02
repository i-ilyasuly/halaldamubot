import type { CardModel } from '../components/AnswerCard';
import type { PlacesData } from '../places/PlacesParts';
import type { PlaceDetail } from '../places/store';
import type { AgentItem, ApiComparison, ApiProduct, ApiXrayItem } from '../api/client';

import type { VoiceAttachment } from '../components/VoiceBubble';

export type Message = {
  id: string;
  role: 'user' | 'assistant';
  text: string;
  html?: string;                       // боттағыдай пішімделген жауап
  streaming?: boolean;                 // жауап әлі жазылып жатыр
  photos?: string[];
  photoMime?: string;                  // retry/edit кезіндегі дұрыс MIME түрі
  audio?: VoiceAttachment;             // пайдаланушы жіберген дауыстық хабарлама
  transcript?: string;                 // ЖИ аудиодан түсінген мәтін
  card?: CardModel;
  pickedOrg?: Extract<AgentItem, { kind: 'company' }>; // пайдаланушы инлайн карточканы басқанда жіберілетін мекеме-көпіршік
  choices?: AgentItem[];               // бірнеше нәтиже — пайдаланушы таңдайды
  entities?: AgentItem[];              // мәтін ішіндегі басылатын бренд сілтемелері үшін
  products?: ApiProduct[];             // сұралған тауарлар, суретімен
  alternatives?: ApiProduct[];         // сертификатты таза халал баламалар
  suggestions?: string[];              // жауап астындағы жалғаспалы сұрақ чиптері
  comparison?: ApiComparison;          // екі брендті қатар салыстыру VS карточкасы
  xray?: ApiXrayItem[];                // құрам рентгені интерактивті чиптері
  links?: { title: string; url: string }[];
  cities?: boolean;                    // «қай қала?» чиптері
  cityList?: string[];                 // сервер қайтарған нақты қалалар тізімі
  ask?: boolean;                       // орналасуды сұрау карточкасы
  question?: string;                   // ask/cities кезінде қайта жіберілетін сұрақ
  places?: PlacesData;
  placeDetails?: PlaceDetail[];
  feedback?: 'up' | 'down';            // сақталған пайдаланушы бағасы
  tools?: string[];                    // кері байланыс кезіндегі құралдар тізімі
  state?: { kind: 'failed' | 'error' | 'nodb'; q?: string };
};

export type Chat = {
  id: string;
  title: string;
  icon?: string;                       // тақырып иконкасының аты (topicPaths.ts)
  updatedAt: number;
  pinned?: boolean;
  messages: Message[];
  memory: { role: 'user' | 'model'; text: string; of?: string }[]; // агентке жіберілетін тарих; of — қай сұрақтан шықты
};
