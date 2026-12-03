import { effect, signal, WritableSignal } from '@angular/core';
import { ActivatedRoute, Router } from '@angular/router';

/**
 * A signal whose value lives in the URL query string, so a filtered view can be bookmarked or
 * shared. A value equal to its default is left out of the URL.
 */
export function queryParamSignals<T extends Record<string, string>>(
  route: ActivatedRoute,
  router: Router,
  defaults: T,
  allowed: Partial<Record<keyof T, readonly string[]>> = {},
): { [K in keyof T]: WritableSignal<string> } {
  const out = {} as { [K in keyof T]: WritableSignal<string> };
  for (const key of Object.keys(defaults) as (keyof T & string)[]) {
    const raw = route.snapshot.queryParamMap.get(key);
    const ok = raw !== null && (!allowed[key] || allowed[key]!.includes(raw));
    out[key] = signal(ok ? raw : defaults[key]);
  }
  effect(() => {
    const queryParams: Record<string, string | null> = {};
    for (const key of Object.keys(defaults)) {
      const value = out[key as keyof T]();
      queryParams[key] = value === defaults[key] || value === '' ? null : value;
    }
    void router.navigate([], { relativeTo: route, queryParams, queryParamsHandling: 'merge', replaceUrl: true });
  });
  return out;
}
