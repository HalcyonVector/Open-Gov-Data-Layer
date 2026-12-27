import type { CSSProperties, ReactNode } from 'react';
import { day } from './data';
import type { Edit, Part } from './data';

type Side = 'old' | 'new';

/**
 * One printed version. Words that are only on the other sheet still take up their space here, unprinted,
 * so the two sheets always line up word for word.
 */
const Words = ({ parts, side }: { parts: Part[]; side: Side }) =>
  parts.map(([kind, text], i) => {
    if (kind === 'gap') return <span key={i}>[…] </span>;
    if (kind === 'same') return <span key={i}>{text} </span>;
    const isHere = (kind === 'cut') === (side === 'old');
    return (
      <span key={i}>
        <span className={isHere ? kind : 'unprinted'}>{text}</span>{' '}
      </span>
    );
  });

const dateLine = (edit: Edit) =>
  edit.dated
    ? `Recalled ${day(edit.dated)}`
    : edit.updated
      ? `Last updated ${day(edit.updated)}`
      : 'No date given';

type Marginalia = Record<string, ReactNode>;

/** On a phone the note sits under its field, so both sheets leave the same room for it. */
const Room = ({ note }: { note: ReactNode }) =>
  note ? (
    <div className="margin-note room" inert>
      {note}
    </div>
  ) : null;

function Sheet({
  edit,
  agency,
  side,
  notes,
}: {
  edit: Edit;
  agency: string;
  side: Side;
  notes: Marginalia;
}) {
  return (
    <div className={`sheet ${side}`} aria-hidden="true">
      <div className="ink">
        <p className="sheet-head">
          <span>{agency}</span>
          <span>No. {edit.id}</span>
        </p>
        {!edit.fields.some((f) => f.name === 'Title') && <p className="field">{edit.title}</p>}
        <div className="field">
          <p>{dateLine(edit)}</p>
          <Room note={notes.date} />
        </div>
        {edit.fields.map((field) => (
          <div className="field" key={field.name}>
            {field.name !== 'Title' && <p className="field-name">{field.name}</p>}
            <p>
              <Words parts={field.parts} side={side} />
            </p>
            <Room note={notes[field.name]} />
          </div>
        ))}
      </div>
    </div>
  );
}

/** The same comparison as ordinary text, for screen readers. */
const Spoken = ({ edit }: { edit: Edit }) => (
  <div className="spoken">
    <h2>{edit.title}</h2>
    {edit.fields.map((field) => (
      <p key={field.name}>
        {field.name}:{' '}
        {field.parts.map(([kind, text], i) =>
          kind === 'cut' ? (
            <del key={i}>Removed: {text}. </del>
          ) : kind === 'added' ? (
            <ins key={i}>Added: {text}. </ins>
          ) : (
            <span key={i}>{text} </span>
          ),
        )}
      </p>
    ))}
  </div>
);

export function Sheets({
  edit,
  agency,
  pull,
  notes,
}: {
  edit: Edit;
  agency: string;
  pull: number;
  notes: Marginalia;
}) {
  return (
    <div
      className="stage"
      style={{ '--pull': pull } as CSSProperties}
      data-apart={pull > 0.04 || undefined}
    >
      <Spoken edit={edit} />
      <div className="pair" key={edit.id + edit.seen + edit.fields.length}>
        <Sheet edit={edit} agency={agency} side="old" notes={notes} />
        <Sheet edit={edit} agency={agency} side="new" notes={notes} />
        <Notes edit={edit} agency={agency} notes={notes} />
      </div>
    </div>
  );
}

/** Notes in the margin, level with the field they explain. Laid out as a third, unprinted sheet. */
const Notes = ({ edit, agency, notes }: { edit: Edit; agency: string; notes: Marginalia }) => (
  <div className="sheet notes">
    <div className="ink">
      <p className="sheet-head unprinted" aria-hidden="true">
        <span>{agency}</span>
        <span>No. {edit.id}</span>
      </p>
      {!edit.fields.some((f) => f.name === 'Title') && (
        <p className="field unprinted" aria-hidden="true">
          {edit.title}
        </p>
      )}
      <div className="field">
        <p className="unprinted" aria-hidden="true">
          {dateLine(edit)}
        </p>
        {notes.date && <p className="margin-note">{notes.date}</p>}
      </div>
      {edit.fields.map((field) => (
        <div className="field" key={field.name}>
          {field.name !== 'Title' && (
            <p className="field-name unprinted" aria-hidden="true">
              {field.name}
            </p>
          )}
          <p className="unprinted" aria-hidden="true">
            <Words parts={field.parts} side="new" />
          </p>
          {notes[field.name] && <p className="margin-note">{notes[field.name]}</p>}
        </div>
      ))}
    </div>
  </div>
);
