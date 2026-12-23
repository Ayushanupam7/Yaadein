import type { Memory, MetricsResponse } from './types';

function makeIllustratedDataUri(opts: {
  title: string;
  subtitle: string;
  top: string;
  bottom: string;
  accent: string;
  restored: boolean;
}): string {
  const { title, subtitle, top, bottom, accent, restored } = opts;
  const borderFrame = restored
    ? ''
    : `<rect x="0" y="0" width="720" height="500" fill="none" stroke="#F0ECE2" stroke-width="44" />`;
  const haze = restored
    ? ''
    : `<rect x="0" y="0" width="720" height="500" fill="#DDD2BE" opacity="0.34" />`;
  const contrastBoost = restored ? '1.08' : '0.88';
  const satBoost = restored ? '1.16' : '0.58';
  const filterId = `f_${restored ? 'after' : 'before'}_${title.replace(/[^a-z0-9]/gi, '')}`;

  const svg = `
    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 720 500" width="720" height="500">
      <defs>
        <linearGradient id="bg_${filterId}" x1="0%" y1="0%" x2="0%" y2="100%">
          <stop offset="0%" stop-color="${top}" />
          <stop offset="100%" stop-color="${bottom}" />
        </linearGradient>
        <filter id="${filterId}">
          <feColorMatrix type="saturate" values="${satBoost}" />
          <feComponentTransfer>
            <feFuncR type="linear" slope="${contrastBoost}" />
            <feFuncG type="linear" slope="${contrastBoost}" />
            <feFuncB type="linear" slope="${contrastBoost}" />
          </feComponentTransfer>
        </filter>
      </defs>
      <g filter="url(#${filterId})">
        <rect width="720" height="500" fill="url(#bg_${filterId})" />
        <circle cx="515" cy="148" r="82" fill="${accent}" opacity="0.88" />
        <ellipse cx="360" cy="455" rx="460" ry="150" fill="${bottom}" opacity="0.92" />
        <!-- Soft family silhouettes -->
        <g fill="#232224" opacity="0.86">
          <circle cx="235" cy="278" r="24" />
          <path d="M196 392 Q235 304 274 392 Z" />
          <circle cx="315" cy="258" r="27" />
          <path d="M270 392 Q315 288 360 392 Z" />
          <circle cx="395" cy="285" r="22" />
          <path d="M362 392 Q395 314 428 392 Z" />
          <circle cx="468" cy="270" r="25" />
          <path d="M428 392 Q468 300 508 392 Z" />
        </g>
        <text x="58" y="428" fill="#FAF6EE" font-family="Georgia, serif" font-size="30" font-weight="500">${title}</text>
        <text x="58" y="458" fill="#EAE0CE" font-family="system-ui, sans-serif" font-size="16">${subtitle}</text>
      </g>
      ${haze}
      ${borderFrame}
    </svg>
  `.trim();

  return `data:image/svg+xml;charset=UTF-8,${encodeURIComponent(svg)}`;
}

export const DEMO_MEMORIES: Memory[] = [
  {
    id: 1,
    family_id: 'demo-family',
    image_url: makeIllustratedDataUri({
      title: 'Jaipur (1998)',
      subtitle: 'Diwali Terrace · Original Scan',
      top: '#A45A34',
      bottom: '#2D2234',
      accent: '#F5C16C',
      restored: false,
    }),
    restored_image_url: makeIllustratedDataUri({
      title: 'Jaipur (1998)',
      subtitle: 'Diwali Terrace · Restored',
      top: '#A45A34',
      bottom: '#2D2234',
      accent: '#F5C16C',
      restored: true,
    }),
    audio_url: null,
    transcript:
      'On Diwali night in Jaipur in 1998, Dadi lined the entire sandstone terrace with clay diyas while Dada handed out warm besan laddoos. We lit sparklers after puja and listened to old film songs echoing across the courtyard.',
    ai_description:
      'Warm evening rooftop scene illuminated by rows of glowing earthen lamps along a weathered parapet, with multi-generational family members dressed in festive silk.',
    occasion: 'Festival',
    approx_year: 1998,
    place: 'Jaipur',
    people_tags: ['Dadi', 'Dada', 'Papa', 'Meera'],
    created_at: '2026-11-28T10:15:00Z',
  },
  {
    id: 2,
    family_id: 'demo-family',
    image_url: makeIllustratedDataUri({
      title: 'Shimla (2001)',
      subtitle: 'Winter Train Trip · Original Scan',
      top: '#849BA8',
      bottom: '#394B57',
      accent: '#ECE6DC',
      restored: false,
    }),
    restored_image_url: makeIllustratedDataUri({
      title: 'Shimla (2001)',
      subtitle: 'Winter Train Trip · Restored',
      top: '#849BA8',
      bottom: '#394B57',
      accent: '#ECE6DC',
      restored: true,
    }),
    audio_url: null,
    transcript:
      'Our winter train trip to Shimla in 2001 was unforgettable. It started snowing right as we walked down Mall Road, and Papa bought roasted peanuts in paper cones while Ananya tried to catch snowflakes on her woollen mittens.',
    ai_description:
      'Misty mountain ridge backdrop with pine trees dusted in snow; family members wrapped in knitted scarves and coats smiling beside a vintage railing.',
    occasion: 'Travel',
    approx_year: 2001,
    place: 'Shimla',
    people_tags: ['Papa', 'Maa', 'Aarav', 'Ananya'],
    created_at: '2026-12-01T14:30:00Z',
  },
  {
    id: 3,
    family_id: 'demo-family',
    image_url: makeIllustratedDataUri({
      title: 'Lucknow (2004)',
      subtitle: 'Summer Holidays · Original Scan',
      top: '#6B8E6D',
      bottom: '#2C4234',
      accent: '#E9D396',
      restored: false,
    }),
    restored_image_url: makeIllustratedDataUri({
      title: 'Lucknow (2004)',
      subtitle: 'Summer Holidays · Restored',
      top: '#6B8E6D',
      bottom: '#2C4234',
      accent: '#E9D396',
      restored: true,
    }),
    audio_url: null,
    transcript:
      "Summer holidays at Nani's house in Lucknow meant cycling around the neem tree every afternoon. Rohan taught me how to balance the red bicycle without training wheels, and afterward Nani always cut sweet Dasheri mangoes in the veranda.",
    ai_description:
      'Sun-dappled courtyard bordered by leafy trees with a child balancing on a vintage red bicycle while relatives watch from a shaded stone step.',
    occasion: 'Childhood',
    approx_year: 2004,
    place: 'Lucknow',
    people_tags: ['Aarav', 'Rohan', 'Nani'],
    created_at: '2026-12-04T09:10:00Z',
  },
  {
    id: 4,
    family_id: 'demo-family',
    image_url: makeIllustratedDataUri({
      title: 'Delhi (1979)',
      subtitle: 'Karol Bagh Studio · Original Scan',
      top: '#7B756D',
      bottom: '#3C3934',
      accent: '#D8CFC2',
      restored: false,
    }),
    restored_image_url: makeIllustratedDataUri({
      title: 'Delhi (1979)',
      subtitle: 'Karol Bagh Studio · Restored',
      top: '#7B756D',
      bottom: '#3C3934',
      accent: '#D8CFC2',
      restored: true,
    }),
    audio_url: null,
    transcript:
      'Dada and Dadi dressed up for this formal studio portrait in Karol Bagh in 1979. They kept the framed print above the teak cabinet for forty years. Dadi always joked that the photographer made them hold still for an eternity.',
    ai_description:
      'Classic vintage studio portrait of a poised couple against a softly lit neutral backdrop, showing fine grain, formal attire, and gentle composed smiles.',
    occasion: 'Portrait',
    approx_year: 1979,
    place: 'Delhi',
    people_tags: ['Dada', 'Dadi'],
    created_at: '2026-12-08T18:05:00Z',
  },
  {
    id: 5,
    family_id: 'demo-family',
    image_url: makeIllustratedDataUri({
      title: 'Pune (2009)',
      subtitle: 'Graduation Morning · Original Scan',
      top: '#5C7B99',
      bottom: '#2C3D4F',
      accent: '#EAD5AC',
      restored: false,
    }),
    restored_image_url: makeIllustratedDataUri({
      title: 'Pune (2009)',
      subtitle: 'Graduation Morning · Restored',
      top: '#5C7B99',
      bottom: '#2C3D4F',
      accent: '#EAD5AC',
      restored: true,
    }),
    audio_url: null,
    transcript:
      "Ananya's college graduation in Pune in 2009 was the proudest morning for our whole family. Maa wiped away tears when they called her name, and we celebrated with filter coffee and chocolate cake on the lawn outside the auditorium.",
    ai_description:
      'Bright outdoor campus portrait capturing a proud graduate in ceremonial robe holding a rolled diploma surrounded by smiling family members in warm sunlight.',
    occasion: 'Milestone',
    approx_year: 2009,
    place: 'Pune',
    people_tags: ['Ananya', 'Maa', 'Papa', 'Aarav'],
    created_at: '2026-12-11T11:45:00Z',
  },
  {
    id: 6,
    family_id: 'demo-family',
    image_url: makeIllustratedDataUri({
      title: 'Goa (2012)',
      subtitle: 'Palolem Sunset · Original Scan',
      top: '#C77A4E',
      bottom: '#3D506E',
      accent: '#F5CB8C',
      restored: false,
    }),
    restored_image_url: makeIllustratedDataUri({
      title: 'Goa (2012)',
      subtitle: 'Palolem Sunset · Restored',
      top: '#C77A4E',
      bottom: '#3D506E',
      accent: '#F5CB8C',
      restored: true,
    }),
    audio_url: null,
    transcript:
      'A spontaneous road trip to Goa in 2012 right after monsoon season. We watched amber sunset clouds reflect over the quiet beach in Palolem and ate grilled seafood by candlelight while talking about where life might take us next.',
    ai_description:
      'Golden-hour coastal horizon framed by palm silhouettes and calm reflecting waves, capturing relaxed travelers laughing along the shoreline.',
    occasion: 'Travel',
    approx_year: 2012,
    place: 'Goa',
    people_tags: ['Aarav', 'Ananya', 'Kabir', 'Priya'],
    created_at: '2026-12-15T16:20:00Z',
  },
];

export const DEMO_METRICS: MetricsResponse = {
  total_memories: DEMO_MEMORIES.length,
  total_searches: 4,
  avg_latency_ms: 346.3,
  p95_latency_ms: 475.1,
  grounded_count: 3,
  fallback_count: 1,
  grounded_rate: 0.75,
  fallback_rate: 0.25,
  model_split: {
    groq_calls: 3,
    gemini_calls: 3,
    fallback_calls: 1,
  },
  memories_by_occasion: {
    Festival: 1,
    Travel: 2,
    Childhood: 1,
    Portrait: 1,
    Milestone: 1,
  },
};
