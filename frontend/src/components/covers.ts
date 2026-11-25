/**
 * Ảnh bìa minh họa cho khóa học – CHỈ mang tính trình bày.
 * Ảnh lấy từ Unsplash (Unsplash License: dùng miễn phí, không bắt buộc ghi nguồn),
 * lưu tại `public/covers/`; nguồn từng ảnh xem `public/covers/SOURCES.md`.
 * Thứ tự: ảnh riêng theo courses.id (BY_ID) → khóa mới: theo chủ đề trong tên → theo lĩnh vực → gradient.
 */
/** Ảnh riêng cho từng khóa trong database (courses.id → file trong public/covers/), chọn thủ công theo nội dung khóa. */
const BY_ID: Record<number, string> = {
  1: 'c087', 2: 'c071', 3: 'c088', 4: 'c083', 5: 'c076', 6: 'c069', 7: 'cloud2', 8: 'c171',
  9: 'cloud1', 10: 'c078', 11: 'py1', 12: 'c003', 13: 'c187', 14: 'c170', 15: 'c177', 16: 'data1',
  17: 'c019', 18: 'c016', 19: 'c009', 20: 'data3', 21: 'c152', 22: 'c134', 23: 'c172', 24: 'proj1',
  25: 'c027', 26: 'c025', 27: 'c026', 28: 'c162', 29: 'proj2', 30: 'c048', 31: 'c050', 32: 'c055',
  33: 'c166', 34: 'c049', 35: 'c192', 36: 'c191', 37: 'c046', 38: 'ux2', 39: 'c141', 40: 'c140',
  41: 'c161', 42: 'c138', 43: 'c139', 44: 'c146', 45: 'excel1', 46: 'c033', 47: 'c175', 48: 'c028',
  49: 'c068', 50: 'c001', 51: 'c020', 52: 'env2', 53: 'ml1', 54: 'c082', 55: 'c183', 56: 'c085',
  57: 'ai2', 58: 'c093', 59: 'c086', 60: 'c002', 61: 'c173', 62: 'c179', 63: 'c180', 64: 'c181',
  65: 'c004', 66: 'mkt2', 67: 'c040', 68: 'c039', 69: 'c041', 70: 'data2', 71: 'c037', 72: 'c036',
  73: 'psy2', 74: 'psy1', 75: 'c102', 76: 'c130', 77: 'c101', 78: 'c045', 79: 'c119', 80: 'c117',
  81: 'c106', 82: 'c060', 83: 'c038', 84: 'c007', 85: 'c044', 86: 'c030', 87: 'c017', 88: 'c188',
  89: 'c150', 90: 'ai1', 91: 'fin1', 92: 'c145', 93: 'c189', 94: 'c042', 95: 'c034', 96: 'c154',
  97: 'c024', 98: 'c029', 99: 'c023', 100: 'c190', 101: 'c081', 102: 'c156', 103: 'c031', 104: 'c149',
  105: 'c006', 106: 'c084', 107: 'c008', 108: 'c182', 109: 'c143', 110: 'code3', 111: 'c010', 112: 'c047',
  113: 'c080', 114: 'c075', 115: 'c079', 116: 'c005', 117: 'ai3', 118: 'c067', 119: 'c116', 120: 'c074',
  121: 'code1', 122: 'c142', 123: 'c072', 124: 'code2', 125: 'c184', 126: 'c176', 127: 'c013', 128: 'c043',
  129: 'c012', 130: 'c070', 131: 'math2', 132: 'c014', 133: 'c090', 134: 'c120', 135: 'c095', 136: 'food1',
  137: 'c105', 138: 'c097', 139: 'c059', 140: 'c129', 141: 'c104', 142: 'c135', 143: 'c110', 144: 'c131',
  145: 'c123', 146: 'c091', 147: 'c124', 148: 'c056', 149: 'kor1', 150: 'c057', 151: 'c157', 152: 'c178',
  153: 'c011', 154: 'c107', 155: 'law1', 156: 'c112', 157: 'c168', 158: 'c100', 159: 'c132', 160: 'math1',
  161: 'c114', 162: 'c118', 163: 'write1', 164: 'c077', 165: 'c185', 166: 'c164', 167: 'c165', 168: 'c126',
  169: 'c148', 170: 'c089', 171: 'c061', 172: 'c163', 173: 'c174', 174: 'c032', 175: 'c021', 176: 'c073',
  177: 'c121', 178: 'c133',
}

type Rule = [RegExp, string[]]

const RULES: Rule[] = [
  [/korean/i, ['kor1']],
  [/english|grammar|punctuation|tenses|writing|emails/i, ['eng1', 'write1', 'eng2']],
  [/\bAI\b|artificial|generative|gemini|agents?\b|tensorflow|neural|deep learning|convolutional|sequence models|object detection/i, ['ai1', 'ai3', 'ai2']],
  [/machine learning|learning algorithms|unsupervised|recommenders/i, ['ml1', 'ai2', 'data1']],
  [/excel|financ|fp&a|markets/i, ['excel1', 'fin1', 'data3']],
  [/secur|cyber/i, ['sec1']],
  [/cloud|aws|azure|data lakes/i, ['cloud1', 'cloud2']],
  [/network|operating system|system administration|technical support|troubleshoot|configuration|internet of things/i, ['cloud2', 'sec1', 'code1']],
  [/python/i, ['py1', 'code2']],
  [/programming|javascript|html|front-end|java\b|git\b|algorithm|matlab|sdlc/i, ['code1', 'code2', 'code3']],
  [/data|sql|analytics|statistic|reproducible|visuali/i, ['data1', 'data2', 'data3']],
  [/psycholog|well-being|mindshift|resilien|therapy|self-assessment|emotional|feedback/i, ['psy1', 'psy2']],
  [/project|agile|time management|supply chain|negotiation/i, ['proj1', 'proj2']],
  [/marketing|commerce|seo|customer|sale|brand|leads|loyalty|social media/i, ['mkt1', 'mkt2', 'sec2']],
  [/ux|design|wireframe|figma|interface|graphic|pattern|art\b/i, ['ux1', 'ux2', 'art1']],
  [/food/i, ['food1']],
  [/medical|neuro|covid|health/i, ['health1', 'health2']],
  [/law\b|civil society|socially just|community/i, ['law1']],
  [/calculus|algebra|probability|game theory|math/i, ['math1', 'math2']],
  [/wind|ecology|waste|hydraulic|pipe/i, ['env1']],
  [/research/i, ['env2']],
  [/egypt|ancient|indigenous/i, ['hist1']],
  [/philosophy|story/i, ['phil1']],
  [/university|learning how to learn|thinking|academic|problem-solving|literacy/i, ['uni2', 'eng2', 'phil1']],
]

const BY_DOMAIN: Record<string, string[]> = {
  'Business': ['proj1', 'proj2'],
  'Computer Science': ['code1', 'code3'],
  'Data Science': ['data1', 'data2'],
  'Information Technology': ['cloud1', 'cloud2'],
  'Social Sciences': ['uni2'],
  'Arts and Humanities': ['art1', 'phil1'],
  'Health': ['health2', 'psy1'],
  'Language Learning': ['eng1', 'eng2'],
  'Personal Development': ['psy2', 'write1'],
  'Physical Science and Engineering': ['env2', 'env1'],
  'Math and Logic': ['math1', 'math2'],
}

export function courseCover(title: string | null | undefined, domain: string | null | undefined, seed = 0): string | null {
  if (BY_ID[seed]) return `/covers/${BY_ID[seed]}.jpg`
  const t = title ?? ''
  const pick = (keys: string[]) => `/covers/${keys[Math.abs(seed) % keys.length]}.jpg`
  for (const [re, keys] of RULES) if (re.test(t)) return pick(keys)
  const d = (domain ?? '').split(';')[0].trim()
  return BY_DOMAIN[d] ? pick(BY_DOMAIN[d]) : null
}
