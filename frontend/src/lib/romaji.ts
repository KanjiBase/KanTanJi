/**
 * Live romaji → hiragana transliteration for the reading exercise.
 *
 * Without this, typing an answer would require a Japanese IME, which most
 * desktop users do not have installed. Kana typed directly (by someone who does
 * have an IME) passes through untouched.
 *
 * Standard Hepburn is what works: `konnichiwa` → こんにちわ, `onna` → おんな,
 * `shinbun` → しんぶん. Because conversion happens in place as you type, the
 * IME habit of doubling n purely to force ん (`sennsei`) cannot be detected —
 * use an apostrophe instead when ん comes before a vowel: `kin'en` → きんえん.
 */

const KANA: Record<string, string> = {
  a: 'あ', i: 'い', u: 'う', e: 'え', o: 'お',

  ka: 'か', ki: 'き', ku: 'く', ke: 'け', ko: 'こ',
  ga: 'が', gi: 'ぎ', gu: 'ぐ', ge: 'げ', go: 'ご',
  kya: 'きゃ', kyu: 'きゅ', kyo: 'きょ',
  gya: 'ぎゃ', gyu: 'ぎゅ', gyo: 'ぎょ',

  sa: 'さ', si: 'し', shi: 'し', su: 'す', se: 'せ', so: 'そ',
  za: 'ざ', zi: 'じ', ji: 'じ', zu: 'ず', ze: 'ぜ', zo: 'ぞ',
  sha: 'しゃ', shu: 'しゅ', sho: 'しょ',
  sya: 'しゃ', syu: 'しゅ', syo: 'しょ',
  ja: 'じゃ', ju: 'じゅ', jo: 'じょ',
  jya: 'じゃ', jyu: 'じゅ', jyo: 'じょ',
  zya: 'じゃ', zyu: 'じゅ', zyo: 'じょ',

  ta: 'た', ti: 'ち', chi: 'ち', tu: 'つ', tsu: 'つ', te: 'て', to: 'と',
  da: 'だ', di: 'ぢ', du: 'づ', de: 'で', do: 'ど',
  cha: 'ちゃ', chu: 'ちゅ', cho: 'ちょ',
  tya: 'ちゃ', tyu: 'ちゅ', tyo: 'ちょ',
  dya: 'ぢゃ', dyu: 'ぢゅ', dyo: 'ぢょ',

  na: 'な', ni: 'に', nu: 'ぬ', ne: 'ね', no: 'の',
  nya: 'にゃ', nyu: 'にゅ', nyo: 'にょ',

  ha: 'は', hi: 'ひ', hu: 'ふ', fu: 'ふ', he: 'へ', ho: 'ほ',
  ba: 'ば', bi: 'び', bu: 'ぶ', be: 'べ', bo: 'ぼ',
  pa: 'ぱ', pi: 'ぴ', pu: 'ぷ', pe: 'ぺ', po: 'ぽ',
  hya: 'ひゃ', hyu: 'ひゅ', hyo: 'ひょ',
  bya: 'びゃ', byu: 'びゅ', byo: 'びょ',
  pya: 'ぴゃ', pyu: 'ぴゅ', pyo: 'ぴょ',

  ma: 'ま', mi: 'み', mu: 'む', me: 'め', mo: 'も',
  mya: 'みゃ', myu: 'みゅ', myo: 'みょ',

  ya: 'や', yu: 'ゆ', yo: 'よ',

  ra: 'ら', ri: 'り', ru: 'る', re: 'れ', ro: 'ろ',
  rya: 'りゃ', ryu: 'りゅ', ryo: 'りょ',

  wa: 'わ', wo: 'を',

  // Small kana, typed with a leading x or l.
  xa: 'ぁ', xi: 'ぃ', xu: 'ぅ', xe: 'ぇ', xo: 'ぉ',
  la: 'ぁ', li: 'ぃ', lu: 'ぅ', le: 'ぇ', lo: 'ぉ',
  xya: 'ゃ', xyu: 'ゅ', xyo: 'ょ',
  lya: 'ゃ', lyu: 'ゅ', lyo: 'ょ',
  xtu: 'っ', ltu: 'っ', xtsu: 'っ', ltsu: 'っ',
  xwa: 'ゎ', lwa: 'ゎ',

  '-': 'ー',
};

const MAX_KEY_LENGTH = 4;
const VOWELS = 'aiueo';
const LATIN = /[a-z]/;

export type RomajiOptions = {
  /**
   * Treat the string as complete: a trailing lone "n" becomes ん. While the
   * user is still typing we leave it as "n" so they can go on to type "na".
   */
  final?: boolean;
};

export function romajiToKana(input: string, { final = false }: RomajiOptions = {}): string {
  const source = input.toLowerCase();
  let output = '';
  let index = 0;

  while (index < source.length) {
    const char = source[index];
    const next = source[index + 1];

    // Anything that is not a-z (kana, punctuation) passes straight through.
    if (!LATIN.test(char) && char !== '-') {
      output += char;
      index += 1;
      continue;
    }

    if (char === 'n') {
      if (next === undefined) {
        // Could still become な/に/…, so only commit once the input is done.
        output += final ? 'ん' : char;
        index += 1;
        continue;
      }
      // An apostrophe forces ん before a vowel: kin'en -> きんえん.
      if (next === "'") {
        output += 'ん';
        index += 2;
        continue;
      }
      // Before a consonant "n" is ん; before a vowel or y it starts な/にゃ/….
      // Note "nn" consumes a single n, so konnichiwa -> こんにちわ.
      if (!VOWELS.includes(next) && next !== 'y') {
        output += 'ん';
        index += 1;
        continue;
      }
    }

    // Doubled consonant -> sokuon: "kko" becomes っこ.
    if (char !== 'n' && !VOWELS.includes(char) && next === char) {
      output += 'っ';
      index += 1;
      continue;
    }

    let matched = false;
    for (let length = Math.min(MAX_KEY_LENGTH, source.length - index); length >= 1; length -= 1) {
      const kana = KANA[source.slice(index, index + length)];
      if (kana) {
        output += kana;
        index += length;
        matched = true;
        break;
      }
    }

    if (!matched) {
      // Incomplete syllable (e.g. a lone "k") -- keep it so the user can finish.
      output += char;
      index += 1;
    }
  }

  return output;
}

/** True once the string contains no leftover latin characters. */
export function isFullyConverted(value: string): boolean {
  return !/[a-z]/i.test(value);
}
