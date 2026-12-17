#!/usr/bin/env tsx
/**
 * Generate generic (no-skill) responses from GPT, Gemini, and Claude
 * for comparison against Founder CLI's framework-enhanced output.
 *
 * Usage:
 *   OPENAI_API_KEY=sk-... ANTHROPIC_API_KEY=sk-... GOOGLE_API_KEY=AI... tsx scripts/generate-comparisons.ts
 *
 * Options:
 *   --ids 1,3,5        Only generate for specific example IDs
 *   --models gpt,gemini Only generate for specific models (gpt, gemini, claude)
 *   --force             Overwrite existing comparison files
 */

import { readFileSync, writeFileSync, readdirSync, existsSync } from 'fs';
import { join } from 'path';
import { generateText } from 'ai';

const EXAMPLES_DIR = join(import.meta.dirname, '..', 'docs', 'examples');
const OUTPUT_DIR = join(import.meta.dirname, '..', 'docs', 'comparisons');

interface Example {
  id: number;
  title: string;
  slug: string;
  category: string;
  tags: string[];
  context: string;
  prompt: string;
  response: string;
  metadata: Record<string, unknown>;
}

interface ModelConfig {
  key: string;
  name: string;
  provider: 'openai' | 'anthropic' | 'google';
  modelId: string;
  envKey: string;
}

const MODELS: ModelConfig[] = [
  { key: 'gpt', name: 'GPT-5.4', provider: 'openai', modelId: 'gpt-5.4', envKey: 'OPENAI_API_KEY' },
  { key: 'gemini', name: 'Gemini 3.1 Pro Preview', provider: 'google', modelId: 'gemini-3.1-pro-preview', envKey: 'GOOGLE_API_KEY' },
  { key: 'claude', name: 'Claude Opus 4.6', provider: 'anthropic', modelId: 'claude-opus-4-6', envKey: 'ANTHROPIC_API_KEY' },
];

function parseArgs() {
  const args = process.argv.slice(2);
  const ids: number[] = [];
  const models: string[] = [];
  let force = false;

  for (let i = 0; i < args.length; i++) {
    if (args[i] === '--ids' && args[i + 1]) {
      ids.push(...args[++i].split(',').map(Number));
    } else if (args[i] === '--models' && args[i + 1]) {
      models.push(...args[++i].split(','));
    } else if (args[i] === '--force') {
      force = true;
    }
  }

  return { ids, models, force };
}

async function getModel(config: ModelConfig) {
  const apiKey = process.env[config.envKey];
  if (!apiKey) return null;

  switch (config.provider) {
    case 'openai': {
      const { createOpenAI } = await import('@ai-sdk/openai');
      return createOpenAI({ apiKey })(config.modelId);
    }
    case 'anthropic': {
      const { createAnthropic } = await import('@ai-sdk/anthropic');
      return createAnthropic({ apiKey })(config.modelId);
    }
    case 'google': {
      const { createGoogleGenerativeAI } = await import('@ai-sdk/google');
      return createGoogleGenerativeAI({ apiKey })(config.modelId);
    }
  }
}

function loadExamples(): Example[] {
  const files = readdirSync(EXAMPLES_DIR).filter(f => f.endsWith('.json')).sort();
  return files.map(f => JSON.parse(readFileSync(join(EXAMPLES_DIR, f), 'utf-8')));
}

function sleep(ms: number) {
  return new Promise(resolve => setTimeout(resolve, ms));
}

async function generateGenericResponse(model: any, prompt: string): Promise<{ text: string; tokensIn: number; tokensOut: number; elapsedMs: number }> {
  const start = Date.now();
  const result = await generateText({
    model,
    prompt,
    maxTokens: 4096,
  });
  const elapsed = Date.now() - start;
  return {
    text: result.text,
    tokensIn: result.usage?.promptTokens ?? 0,
    tokensOut: result.usage?.completionTokens ?? 0,
    elapsedMs: elapsed,
  };
}

async function main() {
  const { ids, models: modelFilter, force } = parseArgs();

  // Check which models have keys
  const availableModels = MODELS.filter(m => {
    if (modelFilter.length && !modelFilter.includes(m.key)) return false;
    if (!process.env[m.envKey]) {
      console.log(`⚠  Skipping ${m.name}: ${m.envKey} not set`);
      return false;
    }
    return true;
  });

  if (availableModels.length === 0) {
    console.error('No API keys found. Set OPENAI_API_KEY, ANTHROPIC_API_KEY, and/or GOOGLE_API_KEY.');
    process.exit(1);
  }

  console.log(`Models: ${availableModels.map(m => m.name).join(', ')}`);

  // Load examples
  let examples = loadExamples();

  // Filter to only examples with frameworks applied (meaningful skill output)
  examples = examples.filter(e => (e.metadata?.frameworks as number) > 0);

  if (ids.length) {
    examples = examples.filter(e => ids.includes(e.id));
  }

  console.log(`Examples to process: ${examples.length}`);

  // Initialize models
  const modelInstances: { config: ModelConfig; model: any }[] = [];
  for (const config of availableModels) {
    const model = await getModel(config);
    if (model) modelInstances.push({ config, model });
  }

  let completed = 0;
  const total = examples.length * modelInstances.length;

  for (const example of examples) {
    const outPath = join(OUTPUT_DIR, `${String(example.id).padStart(3, '0')}-${example.slug}.json`);

    // Load existing comparison or create new
    let comparison: Record<string, unknown> = {};
    if (existsSync(outPath)) {
      comparison = JSON.parse(readFileSync(outPath, 'utf-8'));
    }

    // Ensure base fields
    comparison.id = example.id;
    comparison.title = example.title;
    comparison.slug = example.slug;
    comparison.category = example.category;
    comparison.tags = example.tags;
    comparison.prompt = example.prompt;
    comparison.context = example.context;
    comparison.founderCliResponse = example.response;
    comparison.founderCliMeta = example.metadata;

    if (!comparison.genericResponses) {
      comparison.genericResponses = {};
    }
    const generic = comparison.genericResponses as Record<string, unknown>;

    for (const { config, model } of modelInstances) {
      if (generic[config.key] && !force) {
        console.log(`  ✓ ${example.id}. ${example.title} — ${config.name} (cached)`);
        completed++;
        continue;
      }

      try {
        console.log(`  → ${example.id}. ${example.title} — ${config.name}...`);
        const result = await generateGenericResponse(model, example.prompt);
        generic[config.key] = {
          model: config.name,
          modelId: config.modelId,
          response: result.text,
          tokensIn: result.tokensIn,
          tokensOut: result.tokensOut,
          elapsedMs: result.elapsedMs,
          generatedAt: new Date().toISOString(),
        };
        completed++;
        console.log(`  ✓ ${config.name} done (${result.tokensOut} tokens, ${(result.elapsedMs / 1000).toFixed(1)}s) [${completed}/${total}]`);

        // Rate limit: small delay between calls
        await sleep(500);
      } catch (err: any) {
        console.error(`  ✗ ${config.name} failed: ${err.message}`);
      }
    }

    // Save after each example
    writeFileSync(outPath, JSON.stringify(comparison, null, 2) + '\n');
  }

  console.log(`\nDone! ${completed}/${total} responses generated.`);
  console.log(`Output: ${OUTPUT_DIR}/`);
}

main().catch(err => {
  console.error(err);
  process.exit(1);
});
