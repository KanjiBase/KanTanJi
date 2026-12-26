/** Fetch everything again; or only if handing the queue in changed something there. */
export type Pull = boolean | 'ifChanged';

export type SyncRequest = {
  pull: Pull;
  /** Null for a guest, who has nothing to hand in. */
  userId: string | null;
};

const more = (a: Pull, b: Pull): Pull => (a === true || b === true ? true : a || b);

/**
 * One sync at a time, and none asked for in vain.
 *
 * A sync that is running may be past handing the queue in, so a call made
 * meanwhile cannot simply share it: what it was made for would wait for the
 * next one. It gets a sync of its own right after, shared by every call made
 * until then. What the running one is fetching is not fetched again, unless
 * something is handed in after it: then its copy is from before that.
 */
export function syncTurns<R>(start: (request: SyncRequest) => Promise<R>): (request: SyncRequest) => Promise<R> {
  let running: { request: SyncRequest; done: Promise<R> } | null = null;
  let next: { request: SyncRequest; done: Promise<R> } | null = null;

  const begin = (request: SyncRequest): Promise<R> => {
    const done = start(request).finally(() => {
      running = null;
    });
    running = { request, done };
    return done;
  };

  return (request) => {
    // `next` alone is the moment between the two: it is about to begin.
    if (!running && !next) return begin(request);
    const fetching = running !== null && running.request.pull && running.request.userId === request.userId;
    const own: SyncRequest = { ...request, pull: request.pull && fetching ? 'ifChanged' : request.pull };
    if (next) {
      // Somebody else signed in since: only they have anything to sync now.
      const same = next.request.userId === own.userId;
      next.request = { ...own, pull: same ? more(own.pull, next.request.pull) : own.pull };
      return next.done;
    }
    const after = () => {
      const { request: latest } = next!;
      next = null;
      return begin(latest);
    };
    next = { request: own, done: running!.done.then(after, after) };
    return next.done;
  };
}
