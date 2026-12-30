/**
 * Live romaji → hiragana transliteration for the reading exercise.
 *
 * Without this, typing an answer would require a Japanese IME, which most
 * desktop users do not have installed. Kana typed directly (by someone who does
 * have an IME) passes through untouched.
 *
 * Standard Hepburn is what works: `konnichiwa` → こんにちわ, `onna` → おんな,
 * `shinbun` → しんぶん. The IME habit of doubling n to force ん works too
 * (`sennsei` → せんせい, `kinn` → きん): an n after ん that does not start
 * a syllable is the second half of it. Before a vowel, "nn" is ん and な/に/…
 * (`konnichiwa`), so there ん needs an apostrophe: `kin'en` → きんえん.
 *
 * A syllable typed in capitals becomes katakana: `TEREBI` → テレビ,
 * `KO-HI-` → コーヒー. Grading tells the two scripts apart, so this is how a
 * loanword is written without a Japanese keyboard. Letters still waiting to
 * become a syllable keep their case, so `T` then `E` is テ.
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

/** Hiragana to katakana, for syllables typed in capitals. */
function toKatakana(text: string): string {
  let out = '';
  for (const char of text) {
    const code = char.codePointAt(0) ?? 0;
    // ぁ..ゖ sit 0x60 below ァ..ヶ.
    out += code >= 0x3041 && code <= 0x3096 ? String.fromCodePoint(code + 0x60) : char;
  }
  return out;
}

export function romajiToKana(input: string, { final = false }: RomajiOptions = {}): string {
  // Matched in lower case; the case of what was typed picks the script.
  const source = input.toLowerCase();
  let output = '';
  let index = 0;

  /** The kana for `length` typed letters from `from`: katakana when all were capitals. */
  const write = (kana: string, from: number, length: number) => {
    const typed = input.slice(from, from + length);
    const capitals = typed !== typed.toLowerCase() && typed === typed.toUpperCase();
    output += capitals ? toKatakana(kana) : kana;
  };

  while (index < source.length) {
    const char = source[index];
    const next = source[index + 1];

    // Anything that is not a-z (kana, punctuation) passes straight through.
    if (!LATIN.test(char) && char !== '-') {
      output += input[index];
      index += 1;
      continue;
    }

    if (char === 'n') {
      // The second n of an ん typed as "nn" (sennsei, kinn): the ん is written
      // already, so it is dropped once it cannot start な/にゃ/… any more.
      const afterN = /[んン]$/.test(output);
      if (afterN && (next === undefined ? final : !VOWELS.includes(next) && next !== 'y' && next !== "'")) {
        index += 1;
        continue;
      }
      if (next === undefined) {
        // Could still become な/に/…, so only commit once the input is done.
        if (final) write('ん', index, 1);
        else output += input[index];
        index += 1;
        continue;
      }
      // An apostrophe forces ん before a vowel: kin'en -> きんえん.
      if (next === "'") {
        write('ん', index, 1);
        index += 2;
        continue;
      }
      // Before a consonant "n" is ん; before a vowel or y it starts な/にゃ/….
      // "nn" makes ん of the first n only, so konnichiwa -> こんにちわ.
      if (!VOWELS.includes(next) && next !== 'y') {
        write('ん', index, 1);
        index += 1;
        continue;
      }
    }

    // Doubled consonant -> sokuon: "kko" becomes っこ.
    if (char !== 'n' && !VOWELS.includes(char) && next === char) {
      write('っ', index, 1);
      index += 1;
      continue;
    }

    let matched = false;
    for (let length = Math.min(MAX_KEY_LENGTH, source.length - index); length >= 1; length -= 1) {
      const kana = KANA[source.slice(index, index + length)];
      if (kana) {
        write(kana, index, length);
        index += length;
        matched = true;
        break;
      }
    }

    if (!matched) {
      // Incomplete syllable (e.g. a lone "k") -- keep it, as typed, so the
      // user can finish it (and its case still picks the script).
      output += input[index];
      index += 1;
    }
  }

  return output;
}

/** True once the string contains no leftover latin characters. */
export function isFullyConverted(value: string): boolean {
  return !/[a-z]/i.test(value);
}
