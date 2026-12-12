const NATURAL_PITCHES = [60, 62, 64, 65, 67, 69, 71, 72];

export function StaffNote({ midi, onPlace }: { midi?: number; onPlace?: (midi: number) => void }) {
  const yForMidi = (note: number) => 150 - NATURAL_PITCHES.indexOf(note) * 10;
  const place = (event: React.DragEvent<SVGSVGElement>) => {
    const bounds = event.currentTarget.getBoundingClientRect();
    const y = (event.clientY - bounds.top) * (180 / bounds.height);
    const index = Math.max(0, Math.min(NATURAL_PITCHES.length - 1, Math.round((150 - y) / 10)));
    onPlace?.(NATURAL_PITCHES[index]);
  };
  return <svg viewBox="0 0 320 180" role="img" aria-label={midi === undefined ? 'Blank music staff' : 'Music staff with a note'} style={{ width: '100%', maxWidth: 420, background: 'white', borderRadius: 8 }}
    onDragOver={event => event.preventDefault()} onDrop={place} onClick={place}>
    {[50, 70, 90, 110, 130].map(y => <line key={y} x1="24" x2="296" y1={y} y2={y} stroke="#333" strokeWidth="2" />)}
    {midi !== undefined && <>
      {midi <= 60 && <line x1="145" x2="180" y1={yForMidi(midi)} y2={yForMidi(midi)} stroke="#222" strokeWidth="2" />}
      <ellipse cx="162" cy={yForMidi(midi)} rx="11" ry="7" fill="#18181b" transform={`rotate(-20 162 ${yForMidi(midi)})`} />
      <line x1="172" x2="172" y1={yForMidi(midi)} y2={yForMidi(midi) - 42} stroke="#18181b" strokeWidth="2" />
    </>}
  </svg>;
}
