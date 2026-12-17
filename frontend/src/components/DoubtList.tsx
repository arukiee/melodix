import { useState } from 'react';
import type { Doubt } from '../api/classroom';
import { parseServerDate } from '../services/serverTime';
import { Button } from './Button';
import { Input } from './Input';

/** Question threads between a student and their teacher, newest first, each with a reply box. */
export function DoubtList({ doubts, onSend, showStudent = false, replyLabel }: {
  doubts: Doubt[];
  onSend: (doubtId: string, body: string) => Promise<void>;
  showStudent?: boolean;
  replyLabel: string;
}) {
  const [sending, setSending] = useState<string | null>(null);
  if (doubts.length === 0) return <p style={{ color: 'var(--text-secondary, #888)', margin: 0 }}>No questions yet.</p>;
  return (
    <ul style={{ listStyle: 'none', margin: 0, padding: 0, display: 'flex', flexDirection: 'column', gap: 12 }}>
      {doubts.map(doubt => (
        <li key={doubt.id} style={{ padding: 14, borderRadius: 8, background: 'rgba(255,255,255,0.03)', border: '1px solid rgba(255,255,255,0.08)' }}>
          <div style={{ fontSize: 12, color: '#888', marginBottom: 6 }}>
            {showStudent && <strong style={{ color: '#fff' }}>{doubt.student_name} · </strong>}
            {doubt.class_name}
            {doubt.assignment_title && <> · {doubt.assignment_title}</>}
            {doubt.bar && <> · bar {doubt.bar}</>}
            {' · '}
            <span style={{ color: doubt.status === 'open' ? '#eab308' : '#22c55e' }}>{doubt.status === 'open' ? 'Waiting for teacher' : 'Answered'}</span>
          </div>
          {doubt.messages.map((message, index) => (
            <p key={index} style={{ margin: '4px 0', color: message.from_teacher ? '#a5b4fc' : '#e5e7eb' }}>
              <strong>{message.from_teacher ? 'Teacher' : message.author}:</strong> {message.body}
              <small style={{ color: '#777', marginLeft: 8 }}>{parseServerDate(message.created_at).toLocaleString()}</small>
            </p>
          ))}
          <form style={{ marginTop: 8 }} onSubmit={async event => {
            event.preventDefault();
            const form = event.currentTarget;
            const body = String(new FormData(form).get('body')).trim();
            if (!body) return;
            setSending(doubt.id);
            try {
              await onSend(doubt.id, body);
              form.reset();
            } catch { alert('Could not send. Please try again.'); }
            setSending(null);
          }}>
            <Input label={replyLabel} id={'doubt-' + doubt.id} name="body" required maxLength={1000} />
            <Button type="submit" variant="secondary" disabled={sending === doubt.id}>Send</Button>
          </form>
        </li>
      ))}
    </ul>
  );
}
