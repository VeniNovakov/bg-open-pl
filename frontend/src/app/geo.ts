/**
 * Bulgaria on a flat map: outline (Natural Earth 1:50m, public domain), a small gazetteer of
 * towns that host or could host meets, and distance helpers. Nothing is fetched at runtime.
 */

/** Equirectangular projection, x scaled by cos(42.7 deg): 100 px per degree of latitude. */
const LON0 = 22.243623436234365;
const LAT1 = 44.3374670638894;
const K = 0.7349145951499598;
const S = 100;

export const BG_WIDTH = 473.5;
export const BG_HEIGHT = 319.5;

export const BG_OUTLINE =
  'M424.0 236.9 L414.3 235.2 L410.8 235.7 L408.4 238.1 L403.9 237.6 L398.1 237.6 L392.3 240.5 L388.9 241.6 L384.4 239.0 L376.2 231.2 L371.1 225.8 L367.4 224.4 L363.7 226.0 L350.5 227.9 L347.3 231.0 L341.0 234.6 L334.9 236.2 L325.9 237.4 L321.4 237.2 L318.8 239.0 L316.4 244.0 L315.0 249.0 L313.7 251.1 L302.6 253.6 L300.2 256.5 L299.4 259.3 L299.7 262.1 L290.7 259.3 L283.8 261.2 L282.2 263.3 L280.9 266.4 L281.7 269.7 L284.4 273.0 L286.7 281.5 L287.5 290.2 L285.9 295.2 L280.9 298.7 L270.3 302.5 L260.3 300.8 L255.8 302.2 L248.4 302.7 L241.2 303.7 L230.6 307.4 L221.1 309.5 L212.4 302.2 L202.1 297.3 L191.2 294.4 L187.5 296.4 L185.9 298.2 L176.9 291.8 L173.0 289.5 L170.9 287.1 L167.2 278.6 L165.0 278.2 L157.6 281.3 L150.5 281.2 L146.0 280.6 L133.3 281.0 L131.4 286.9 L129.8 287.8 L127.2 288.5 L120.3 288.1 L111.6 292.4 L102.3 295.1 L94.9 295.2 L87.5 293.8 L83.0 294.7 L73.2 295.2 L67.1 301.5 L57.4 301.1 L49.4 300.1 L50.5 298.2 L52.1 273.2 L56.0 262.1 L55.8 259.8 L55.0 258.1 L51.5 256.2 L48.9 250.3 L43.6 234.5 L40.7 231.2 L32.2 227.9 L24.8 223.2 L18.7 217.3 L7.3 202.3 L13.2 200.8 L14.8 197.8 L20.6 189.7 L21.1 185.7 L20.6 183.4 L16.9 179.4 L14.2 170.8 L16.1 162.8 L16.3 158.6 L14.5 154.6 L16.3 149.6 L20.6 146.8 L23.2 145.9 L34.1 145.4 L40.9 135.2 L45.2 131.9 L49.4 126.1 L51.3 124.1 L53.1 119.5 L53.9 115.0 L45.2 108.4 L42.3 103.7 L38.6 98.4 L33.3 94.7 L23.0 88.3 L18.7 81.9 L16.9 73.5 L14.2 67.1 L11.1 63.1 L10.5 59.6 L9.2 55.7 L8.9 47.5 L11.3 36.7 L12.9 33.1 L16.6 31.9 L26.1 26.1 L26.4 18.9 L28.3 14.3 L31.2 11.7 L33.8 10.0 L39.1 14.2 L51.5 20.9 L57.6 26.0 L57.4 29.1 L54.4 32.0 L49.2 35.0 L46.0 39.0 L44.9 43.9 L46.0 47.3 L49.7 50.3 L72.2 46.3 L94.9 48.4 L125.3 55.1 L145.7 57.4 L160.8 54.3 L188.6 59.8 L214.2 65.0 L239.1 66.6 L252.9 62.6 L262.7 57.0 L271.1 46.6 L292.0 33.1 L312.1 25.3 L338.3 19.2 L356.1 16.9 L358.4 19.2 L380.9 31.7 L390.7 31.7 L398.9 34.0 L401.8 37.3 L403.9 38.1 L414.5 35.0 L419.3 41.9 L426.7 51.5 L439.4 56.5 L450.5 59.3 L454.2 59.6 L466.1 59.5 L464.3 83.6 L457.1 94.9 L446.5 91.1 L432.8 94.2 L425.6 106.9 L421.4 110.7 L417.7 115.2 L415.3 131.7 L414.8 158.8 L409.8 162.1 L405.0 163.1 L385.2 186.9 L396.5 193.7 L401.6 198.7 L410.0 212.9 L421.7 229.1 L424.0 236.9Z';

export interface City {
  /** All spellings (Bulgarian, Latin); the first is the display name. */
  names: string[];
  lat: number;
  lon: number;
}

export const CITIES: City[] = [
  { names: ["София", "Sofia"], lat: 42.698, lon: 23.322 },
  { names: ["Горна Оряховица", "Gorna Oryahovitsa"], lat: 43.127, lon: 25.699 },
  { names: ["Хасково", "Haskovo"], lat: 41.934, lon: 25.555 },
  { names: ["Дупница", "Dupnitsa"], lat: 42.264, lon: 23.119 },
  { names: ["Свищов", "Svishtov"], lat: 43.617, lon: 25.35 },
  { names: ["Кърджали", "Kardzhali", "Kardjali", "Kurdzhali"], lat: 41.65, lon: 25.368 },
  { names: ["Варна", "Varna"], lat: 43.214, lon: 27.915 },
  { names: ["Перник", "Pernik"], lat: 42.605, lon: 23.038 },
  { names: ["Пловдив", "Plovdiv"], lat: 42.15, lon: 24.75 },
  { names: ["Бургас", "Burgas"], lat: 42.504, lon: 27.463 },
  { names: ["Русе", "Ruse"], lat: 43.849, lon: 25.954 },
  { names: ["Плевен", "Pleven"], lat: 43.417, lon: 24.617 },
  { names: ["Стара Загора", "Stara Zagora"], lat: 42.426, lon: 25.634 },
  { names: ["Сливен", "Sliven"], lat: 42.683, lon: 26.329 },
  { names: ["Шумен", "Shumen"], lat: 43.271, lon: 26.936 },
  { names: ["Велико Търново", "Veliko Tarnovo"], lat: 43.081, lon: 25.629 },
  { names: ["Благоевград", "Blagoevgrad"], lat: 42.012, lon: 23.095 },
  { names: ["Враца", "Vratsa"], lat: 43.21, lon: 23.553 },
  { names: ["Монтана", "Montana"], lat: 43.409, lon: 23.226 },
  { names: ["Видин", "Vidin"], lat: 43.99, lon: 22.882 },
  { names: ["Ловеч", "Lovech"], lat: 43.134, lon: 24.719 },
  { names: ["Габрово", "Gabrovo"], lat: 42.875, lon: 25.334 },
  { names: ["Ямбол", "Yambol"], lat: 42.484, lon: 26.503 },
  { names: ["Добрич", "Dobrich"], lat: 43.567, lon: 27.828 },
  { names: ["Търговище", "Targovishte"], lat: 43.251, lon: 26.572 },
  { names: ["Разград", "Razgrad"], lat: 43.527, lon: 26.524 },
  { names: ["Силистра", "Silistra"], lat: 44.117, lon: 27.26 },
  { names: ["Смолян", "Smolyan"], lat: 41.577, lon: 24.701 },
  { names: ["Кюстендил", "Kyustendil"], lat: 42.284, lon: 22.691 },
  { names: ["Пазарджик", "Pazardzhik"], lat: 42.193, lon: 24.333 },
  { names: ["Сандански", "Sandanski"], lat: 41.566, lon: 23.282 },
  { names: ["Самоков", "Samokov"], lat: 42.337, lon: 23.554 },
  { names: ["Ботевград", "Botevgrad"], lat: 42.906, lon: 23.789 },
  { names: ["Асеновград", "Asenovgrad"], lat: 42.016, lon: 24.876 },
  { names: ["Казанлък", "Kazanlak"], lat: 42.619, lon: 25.393 },
  { names: ["Димитровград", "Dimitrovgrad"], lat: 42.059, lon: 25.596 },
  { names: ["Петрич", "Petrich"], lat: 41.396, lon: 23.207 },
  { names: ["Банско", "Bansko"], lat: 41.838, lon: 23.489 },
];

export function project(lat: number, lon: number): { x: number; y: number } {
  return { x: (lon - LON0) * K * S, y: (LAT1 - lat) * S };
}

const fold = (s: string) =>
  s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/ё/g, 'е');

const INDEX = CITIES.flatMap((c) => c.names.map((n) => ({ key: fold(n), city: c })));

/**
 * The town of a meet. Titles end in "... - Town" and the parser's own city is tried first; a
 * town that is not in the gazetteer returns null, and the meet is left off the map.
 */
export function cityOf(title: string | null, city: string | null): City | null {
  const parts = (title ?? '').split(/\s[–—-]\s/);
  for (const text of [city, parts[parts.length - 1], title]) {
    if (!text) continue;
    const t = fold(text);
    const hit = INDEX.filter((e) => t.includes(e.key)).sort((a, b) => b.key.length - a.key.length)[0];
    if (hit) return hit.city;
  }
  return null;
}

/** Straight-line distance in km. */
export function distanceKm(a: City, b: City): number {
  const rad = (d: number) => (d * Math.PI) / 180;
  const h =
    Math.sin(rad(b.lat - a.lat) / 2) ** 2 +
    Math.cos(rad(a.lat)) * Math.cos(rad(b.lat)) * Math.sin(rad(b.lon - a.lon) / 2) ** 2;
  return 2 * 6371 * Math.asin(Math.sqrt(h));
}
