import { register } from 'node:module';

// Hooks run on their own thread, so the resolver has to live in its own file.
register('./ts-resolver.mjs', import.meta.url);
