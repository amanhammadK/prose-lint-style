interface VoiceProfile {
  name: string;
  tone: "formal" | "casual" | "friendly" | "authoritative" | "playful";
  formalityRange: [number, number];
  keywords: string[];
  forbiddenWords: string[];
  maxExclamationMarks: number;
  maxEmoji: number;
}

interface AnalysisResult {
  text: string;
  toneScore: number;
  formalityScore: number;
  consistencyScore: number;
  detectedTone: string;
  matches: string[];
  violations: string[];
  suggestions: string[];
}

const PROFILES: Record<string, VoiceProfile> = {
  corporate: { name: "corporate", tone: "formal", formalityRange: [0.7, 1.0], keywords: ["we are committed", "solutions", "stakeholders", "leverage"], forbiddenWords: ["gonna", "wanna", "lol", "omg", "btw"], maxExclamationMarks: 0, maxEmoji: 0 },
  startup: { name: "startup", tone: "casual", formalityRange: [0.3, 0.6], keywords: ["disrupt", "innovate", "pivot", "scale", "growth"], forbiddenWords: ["pursuant to", "herein", "notwithstanding"], maxExclamationMarks: 2, maxEmoji: 3 },
  luxury: { name: "luxury", tone: "authoritative", formalityRange: [0.6, 0.9], keywords: ["exquisite", "craftsmanship", "heritage", "timeless", "elegant"], forbiddenWords: ["cheap", "bargain", "deal", "sale", "discount"], maxExclamationMarks: 0, maxEmoji: 0 },
  friendly: { name: "friendly", tone: "friendly", formalityRange: [0.2, 0.5], keywords: ["welcome", "happy to help", "love", "enjoy", "awesome"], forbiddenWords: ["pursuant", "hereafter", "aforementioned"], maxExclamationMarks: 3, maxEmoji: 5 }
};

export async function process(data: any): Promise<any> {
  const { text, profileName = "corporate", customProfile } = data;
  if (!text || typeof text !== "string") throw new Error("text is required");
  const profile = customProfile || PROFILES[profileName] || PROFILES.corporate;
  const result: AnalysisResult = {
    text,
    toneScore: analyzeTone(text, profile),
    formalityScore: analyzeFormality(text),
    consistencyScore: analyzeConsistency(text, profile),
    detectedTone: detectTone(text),
    matches: findMatches(text, profile.keywords),
    violations: findViolations(text, profile),
    suggestions: generateSuggestions(text, profile)
  };
  return { ...result, timestamp: new Date().toISOString() };
}

function analyzeTone(text: string, profile: VoiceProfile): number {
  const lower = text.toLowerCase();
  let score = 0.5;
  if (profile.tone === "formal") {
    if (/\b(therefore|furthermore|consequently|moreover)\b/.test(lower)) score += 0.2;
    if (/\b(hey|hi|yo|sup)\b/.test(lower)) score -= 0.3;
  } else if (profile.tone === "casual" || profile.tone === "friendly") {
    if (/\b(hey|hi|awesome|love|great)\b/.test(lower)) score += 0.2;
    if (/\b(pursuant|herein|notwithstanding)\b/.test(lower)) score -= 0.3;
  } else if (profile.tone === "authoritative") {
    if (/\b(established|proven|trusted|premium)\b/.test(lower)) score += 0.2;
  }
  return Math.max(0, Math.min(1, score));
}

function analyzeFormality(text: string): number {
  let score = 0.5;
  if (/\b(I|me|my|mine)\b/.test(text)) score -= 0.1;
  if (/\b(we|our|us)\b/.test(text)) score += 0.05;
  if (/!!!/.test(text)) score -= 0.2;
  if (/\b(please|kindly|respectfully)\b/.test(text)) score += 0.15;
  if (/\b(gonna|wanna|gotta|y'all)\b/.test(text)) score -= 0.3;
  if (/emoji|[\u{1F600}-\u{1F9FF}]/u.test(text)) score -= 0.1;
  return Math.max(0, Math.min(1, score));
}

function analyzeConsistency(text: string, profile: VoiceProfile): number {
  const sentences = text.split(/[.!?]+/).filter(s => s.trim().length > 0);
  if (sentences.length <= 1) return 1.0;
  const formalityScores = sentences.map(s => analyzeFormality(s));
  const mean = formalityScores.reduce((a, b) => a + b, 0) / formalityScores.length;
  const variance = formalityScores.reduce((s, v) => s + (v - mean) ** 2, 0) / formalityScores.length;
  return Math.max(0, 1 - variance * 2);
}

function detectTone(text: string): string {
  const lower = text.toLowerCase();
  if (/\b(buy now|limited time|act fast|discount|sale)\b/.test(lower)) return "promotional";
  if (/\b(thank you|grateful|appreciate|sincerely)\b/.test(lower)) return "grateful";
  if (/\b(alert|warning|urgent|immediate)\b/.test(lower)) return "urgent";
  if (/\b(imagine|dream|inspire|journey)\b/.test(lower)) return "inspirational";
  if (/\b(how|what|why|when)\b/.test(lower) && /\?/.test(text)) return "inquisitive";
  return "neutral";
}

function findMatches(text: string, keywords: string[]): string[] {
  const lower = text.toLowerCase();
  return keywords.filter(k => lower.includes(k.toLowerCase()));
}

function findViolations(text: string, profile: VoiceProfile): string[] {
  const violations: string[] = [];
  const lower = text.toLowerCase();
  profile.forbiddenWords.forEach(w => {
    if (lower.includes(w.toLowerCase())) violations.push(`Contains forbidden word: "${w}"`);
  });
  const exclamationCount = (text.match(/!/g) || []).length;
  if (exclamationCount > profile.maxExclamationMarks) {
    violations.push(`Too many exclamation marks: ${exclamationCount} (max: ${profile.maxExclamationMarks})`);
  }
  const emojiCount = (text.match(/[\u{1F600}-\u{1F9FF}]/gu) || []).length;
  if (emojiCount > profile.maxEmoji) {
    violations.push(`Too many emoji: ${emojiCount} (max: ${profile.maxEmoji})`);
  }
  const formality = analyzeFormality(text);
  if (formality < profile.formalityRange[0] || formality > profile.formalityRange[1]) {
    violations.push(`Formality score ${formality.toFixed(2)} outside range [${profile.formalityRange[0]}, ${profile.formalityRange[1]}]`);
  }
  return violations;
}

function generateSuggestions(text: string, profile: VoiceProfile): string[] {
  const suggestions: string[] = [];
  const lower = text.toLowerCase();
  if (profile.tone === "formal" && /\b(hey|hi|yo)\b/.test(lower)) {
    suggestions.push("Replace casual greetings with formal alternatives (e.g., 'Dear' or 'Greetings')");
  }
  if (/!!!/.test(text)) {
    suggestions.push("Reduce exclamation marks for a more professional tone");
  }
  if (/[emoji]/i.test(text)) {
    suggestions.push("Remove emoji for formal/authoritative profiles");
  }
  if (text.split(" ").length < 10) {
    suggestions.push("Consider expanding the text with more detail");
  }
  return suggestions;
}

export async function validate(config: any): Promise<any> {
  const errors: string[] = [];
  if (!config.profile && !config.text) errors.push("profile or text required");
  return { valid: errors.length === 0, errors, config };
}
