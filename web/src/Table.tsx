import { useState } from 'react';
import type { ReactNode } from 'react';
import { flushSync } from 'react-dom';
import { Button } from '@astryxdesign/core/Button';
import { Heading } from '@astryxdesign/core/Heading';
import { Slider } from '@astryxdesign/core/Slider';
import { Text } from '@astryxdesign/core/Text';
import { day } from './data';
import type { Edit, Results } from './data';
import { Out } from './Out';
import { Sheets } from './Sheets';

const CANDLES = '6277';
const LISTED = 6;

/** What a reader should know about the edit on the table, by the field it belongs next to. */
function notesFor(edit: Edit, data: Results): Record<string, ReactNode> {
  const notes: Record<string, ReactNode> = {};
  const { candles } = data;
  if (edit.source === 'cpsc_recalls' && edit.id === CANDLES && candles.same_as_lighters) {
    notes['Consumer contact'] = (
      <>
        <b>This is another company’s number.</b> It is word for word the contact line of{' '}
        <Out href={candles.lighters_url}>Kikkerland’s lighter recall</Out>, the record just before
        this one.{' '}
        {candles.fixed
          ? `Corrected by ${day(candles.fixed)}.`
          : `Still there on ${day(candles.checked)}.`}{' '}
        The agency gives no reason.
      </>
    );
  }
  if (edit.silent)
    notes.date = (
      <>
        <b>The text changed. The date didn’t.</b> Anyone checking “last updated” would think nothing
        was new.
      </>
    );
  return notes;
}

export function Table({ data }: { data: Results }) {
  const first = Math.max(
    data.edits.findIndex((e) => e.source === 'cpsc_recalls' && e.id === CANDLES),
    0,
  );
  const [chosen, setChosen] = useState(first);
  const [isAll, setAll] = useState(false);
  const [pull, setPull] = useState(0);
  const agencies = Object.fromEntries(
    data.holdings.map((h) => [
      h.id,
      h.agency === 'All product types' ? 'Government of Canada' : h.agency,
    ]),
  );
  const edit = data.edits[chosen];
  const choose = (i: number) => {
    flushSync(() => setChosen(i));
    // If the start of the new notice is off the screen, go up to it. On a phone the list is below the sheets.
    const stage = document.querySelector('.stage');
    if (stage && stage.getBoundingClientRect().top < 0) stage.scrollIntoView();
  };
  return (
    <section className="table" id="edits">
      <div className="intro">
        <Heading level={2} className="title">
          Then the notices get rewritten
        </Heading>
        <Text as="p" display="block">
          Here are the old and new versions of one notice, laid on top of each other. Words in both
          print black. <span className="cut">Red</span> words were removed.{' '}
          <span className="added">Blue</span> words were added.
        </Text>
        <Slider
          label="Pull the sheets apart"
          value={pull}
          onChange={(value: number) => setPull(value)}
          valueDisplay="none"
        />
        <nav className="edits" aria-label="Edited notices">
          <Heading level={3} className="small-title">
            Edits caught since 23 December 2026
          </Heading>
          <ol>
            {data.edits.slice(0, isAll ? undefined : LISTED).map((e, i) => (
              <li key={i}>
                <button type="button" aria-pressed={i === chosen} onClick={() => choose(i)}>
                  <span>{e.title}</span>
                  <small>
                    {day(e.seen)},{' '}
                    {e.fields.length === 1
                      ? e.fields[0].name.toLowerCase()
                      : `${e.fields.length} parts`}{' '}
                    changed
                  </small>
                </button>
              </li>
            ))}
          </ol>
          {!isAll && data.edits.length > LISTED && (
            <Button label={`Show all ${data.edits.length} edits`} onClick={() => setAll(true)} />
          )}
        </nav>
      </div>
      <div className="work">
        <Sheets
          edit={edit}
          agency={agencies[edit.source]}
          pull={pull / 100}
          notes={notesFor(edit, data)}
        />
        <Text as="p" display="block" className="source">
          <Out href={edit.url}>The notice on the official site</Out>. The mark […] stands for text
          left out here.
        </Text>
      </div>
    </section>
  );
}
