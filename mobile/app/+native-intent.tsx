// Сыртқы сілтемелерді (Telegram OIDC қайту сілтемесі) /tglogin бетіне бұрады.
export function redirectSystemPath({ path }: { path: string; initial: boolean }) {
  try {
    const appLink = /^https:\/\/app[\w-]+-login\.tg\.dev\/tglogin\/?(\?[^#]*)?(?:#.*)?$/.exec(path);
    if (appLink) return `/tglogin${appLink[1] ?? ''}`;
    const custom = /^halaldamu:\/\/tglogin\/?(\?[^#]*)?(?:#.*)?$/.exec(path);
    if (custom) return `/tglogin${custom[1] ?? ''}`;
    return path;
  } catch {
    return '/';
  }
}
