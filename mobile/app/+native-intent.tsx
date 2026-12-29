// Сыртқы сілтемелерді (Telegram OIDC қайту сілтемесі) /tglogin бетіне бұрады.
function extractQuery(qs?: string, hash?: string) {
  if (qs && qs.length > 1) return qs;
  if (hash && hash.length > 1 && /(?:^|#|&)(?:code|error|state)=/i.test(hash)) {
    return `?${hash.slice(1)}`;
  }
  return '';
}

export function redirectSystemPath({ path }: { path: string; initial: boolean }) {
  try {
    const appLink = /^https:\/\/app[\w-]+-login\.tg\.dev\/tglogin\/?(\?[^#]*)?(#.*)?$/i.exec(path);
    if (appLink) return `/tglogin${extractQuery(appLink[1], appLink[2])}`;
    const custom = /^halaldamu:\/\/tglogin\/?(\?[^#]*)?(#.*)?$/i.exec(path);
    if (custom) return `/tglogin${extractQuery(custom[1], custom[2])}`;
    return path;
  } catch {
    return '/';
  }
}
