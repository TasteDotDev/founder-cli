#!/usr/bin/env tsx
/**
 * Build index.json for the comparison page.
 * Run after generating comparisons to update the file list.
 */
import { readdirSync, writeFileSync } from 'fs';
import { join } from 'path';

const DIR = join(import.meta.dirname, '..', 'docs', 'comparisons');
const files = readdirSync(DIR).filter(f => f.endsWith('.json') && f !== 'index.json').sort();

writeFileSync(
  join(DIR, 'index.json'),
  JSON.stringify({ files, count: files.length, generatedAt: new Date().toISOString() }, null, 2) + '\n'
);

console.log(`index.json: ${files.length} comparison files indexed.`);
