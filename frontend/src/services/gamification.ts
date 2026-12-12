export function lessonXp(isSong: boolean, stars: number): number {
  return (isSong ? 20 : 10) + stars * 5;
}
