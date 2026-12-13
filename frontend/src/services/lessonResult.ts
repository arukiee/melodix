// Pure choices for the lesson result screen, kept apart from React so they can be unit tested.
export interface ResultFacts { passed: boolean; status: 'available' | 'completed'; placement_kept: boolean; next_unlocked: boolean }
export interface Destination { href: string; label: string }

export const BACK_TO_COURSE: Destination = { href: '/course', label: 'Back to course' };

/** Where "Continue" goes after a run: the server's continue_target, or the course page if it could not be fetched. Never a guessed lesson. */
export const continueDestination = (target: Destination | null): Destination => (target?.href ? target : BACK_TO_COURSE);

export const resultHeading = (r: ResultFacts): string =>
  r.placement_kept ? 'Placement kept' : r.passed ? 'Lesson passed' : r.status === 'completed' ? 'Previous completion kept' : 'Not passed yet';

/** Only a learner whose lesson is still unpassed (and not placed) is told the pass mark. */
export const showsPassHint = (r: ResultFacts): boolean => !r.passed && !r.placement_kept && r.status !== 'completed';

/** Continue is offered when the path ahead is open: a pass, a kept placement, or a completion that still stands. */
export const showsContinue = (r: ResultFacts): boolean => r.next_unlocked;
