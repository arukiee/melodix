// The backend stores SQLite timestamps without a timezone; they are UTC, so mark them as such before parsing.
export const toUtcIso = (value: string) => (value && !/(Z|[+-]\d\d:?\d\d)$/i.test(value) ? `${value}Z` : value);

export const parseServerDate = (value: string) => new Date(toUtcIso(value));
