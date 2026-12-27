import { useDeferredValue, useEffect, useMemo, useRef, useState } from 'react';
import type { CSSProperties } from 'react';
import { Button } from '@astryxdesign/core/Button';
import { Heading } from '@astryxdesign/core/Heading';
import { Text } from '@astryxdesign/core/Text';
import { TextInput } from '@astryxdesign/core/TextInput';
import { count, day } from './data';
import type { Good, Recent, Results } from './data';
import { Out } from './Out';

const STEP = 48;
const ELSEWHERE = 8;
const EVERYTHING = 'Everything';
const PAINT: Record<string, string> = {
  [EVERYTHING]: 'all',
  'Fire and burns': 'fire',
  'Swallowing and poison': 'swallow',
  'Choking and trapping': 'choke',
  'Falls and crashes': 'fall',
  Drowning: 'drown',
  'Cuts and shocks': 'cut',
  'Other dangers': 'other',
};
const fold = (text: string) => text.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase();

/** Display size that gives a long rifle and a tall fridge about the same area on the shelf. */
const size = ({ w, h }: Good) => {
  const height = Math.min(148, Math.sqrt((17000 * h) / w), (215 * h) / w);
  return { width: Math.round((height * w) / h), height: Math.round(height) };
};

function Item({ good, index, onOpen }: { good: Good; index: number; onOpen: () => void }) {
  const { width, height } = size(good);
  return (
    <li className="spot" style={{ '--wait': `${Math.min(index, 24) * 9}ms` } as CSSProperties}>
      <button type="button" onClick={onOpen}>
        <img
          src={`./photos/${good.file}`}
          alt=""
          width={width}
          height={height}
          loading={index < 24 ? 'eager' : 'lazy'}
          data-cut={good.cut || undefined}
        />
        <span className="tag">
          <b>{good.aisle}</b>
          <span>{good.name}</span>
        </span>
      </button>
    </li>
  );
}

function Label({ good, onClose }: { good: Good; onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const text = useRef<HTMLDivElement>(null);
  useEffect(() => {
    dialog.current?.showModal();
    // Focus would otherwise land on the link at the bottom and scroll a phone past the photo.
    text.current?.focus({ preventScroll: true });
    dialog.current?.scrollTo(0, 0);
  }, []);
  const facts = [
    ['What can happen', good.hazard],
    ['Reported injuries', good.injuries],
    ['Sold', good.units],
    ['What to do', good.remedy],
  ];
  return (
    <dialog
      ref={dialog}
      className="label"
      aria-labelledby="label-title"
      onClose={onClose}
      onClick={(e) => {
        if (e.target === dialog.current) dialog.current?.close();
      }}
    >
      <div className="label-inner">
        <div className="label-photo">
          <img src={`./photos/${good.file}`} alt={good.name} width={good.w} height={good.h} />
        </div>
        <div className="label-text" ref={text} tabIndex={-1}>
          <Heading level={2} id="label-title" className="label-title">
            {good.name}
          </Heading>
          <p>Recalled {day(good.day)}</p>
          <dl>
            {facts
              .filter(([, value]) => value)
              .map(([name, value]) => (
                <div key={name}>
                  <dt>{name}</dt>
                  <dd>{value}</dd>
                </div>
              ))}
          </dl>
          <div className="label-actions">
            <Out href={good.url}>Read the official notice</Out>
            <Button
              label="Put it back"
              size="lg"
              variant="primary"
              onClick={() => dialog.current?.close()}
            />
          </div>
        </div>
      </div>
    </dialog>
  );
}

/** Notices from the other countries, which are listed by name because their photos are not collected. */
function Elsewhere({ recent, words }: { recent: Recent; words: string[] }) {
  const folded = useMemo(() => recent.rows.map((row) => fold(`${row[1]} ${row[4]}`)), [recent]);
  const us = recent.sources.indexOf('United States, products');
  const found = recent.rows.filter(
    (row, i) => row[0] !== us && words.every((word) => folded[i].includes(word)),
  );
  if (found.length === 0) return null;
  return (
    <div className="elsewhere">
      <Heading level={2} className="small-title">
        {count(found.length)} more in other countries and US food
      </Heading>
      <ol>
        {found.slice(0, ELSEWHERE).map((row) => (
          <li key={row[3] + row[1]}>
            <span>
              {recent.sources[row[0]]}, <time dateTime={row[2]}>{day(row[2])}</time>
            </span>
            <span lang={recent.sources[row[0]] === 'France' ? 'fr' : undefined}>
              <Out href={row[3]}>{row[1]}</Out>
            </span>
          </li>
        ))}
      </ol>
      {found.length > ELSEWHERE && <p>The newest {ELSEWHERE} are shown.</p>}
    </div>
  );
}

export function Shop({ data }: { data: Results }) {
  const [goods, setGoods] = useState(data.shelf);
  const [recent, setRecent] = useState<Recent | null>(null);
  const [aisle, setAisle] = useState(EVERYTHING);
  const [term, setTerm] = useState('');
  const [shown, setShown] = useState(STEP);
  const [open, setOpen] = useState<Good | null>(null);
  const isAsked = useRef(false);
  const total = data.aisles.reduce((sum, [, n]) => sum + n, 0);

  useEffect(() => {
    fetch('./shelf.json')
      .then((answer) => answer.json())
      .then(setGoods)
      .catch(() => {});
  }, []);
  const search = (value: string) => {
    setTerm(value);
    setAisle(EVERYTHING);
    setShown(STEP);
    const text = value.trim();
    // Keeps the search in the address, so it can be shared or reloaded.
    history.replaceState(null, '', text ? `?q=${encodeURIComponent(text)}` : location.pathname);
    if (text && !isAsked.current) {
      isAsked.current = true;
      // The other countries' list is large, so it is downloaded only for a search.
      fetch('./recent.json')
        .then((answer) => answer.json())
        .then(setRecent)
        .catch(() => {
          isAsked.current = false;
        });
    }
  };
  useEffect(() => {
    const asked = new URLSearchParams(location.search).get('q');
    if (asked) search(asked);
  }, []);

  const wanted = useDeferredValue(fold(term.trim()));
  const words = useMemo(() => (wanted.length > 1 ? wanted.split(/\s+/) : []), [wanted]);
  const picked = useMemo(
    () =>
      goods.filter(
        (g) =>
          (aisle === EVERYTHING || g.aisle === aisle) &&
          (words.length === 0 || words.every((w) => fold(`${g.name} ${g.hazard}`).includes(w))),
      ),
    [goods, aisle, words],
  );

  return (
    <section className="shop" style={{ '--wall': `var(--paint-${PAINT[aisle]})` } as CSSProperties}>
      <div className="signs">
        <div className="sign main-sign">
          <Heading level={1} className="sign-title">
            Everything on these shelves was recalled
          </Heading>
          <p>
            {count(total)} US recalls from the past year, shown in the photos from their official
            notices
          </p>
        </div>
        <div className="sign search-sign">
          <TextInput
            label="Do you own one?"
            type="search"
            size="lg"
            value={term}
            onChange={search}
            hasClear
            htmlName="q"
            autoComplete="off"
            enterKeyHint="search"
            width="100%"
            placeholder="Try heater, teddy or battery"
          />
        </div>
      </div>
      <div className="aisles" role="group" aria-label="Aisles">
        {[[EVERYTHING, total] as [string, number], ...data.aisles].map(([name, n]) => (
          <button
            type="button"
            key={name}
            aria-pressed={name === aisle}
            style={{ '--paint': `var(--paint-${PAINT[name]})` } as CSSProperties}
            onClick={() => {
              setAisle(name);
              setTerm('');
              setShown(STEP);
            }}
          >
            {name} <span>{n}</span>
          </button>
        ))}
      </div>
      <p className="spoken" role="status">
        {words.length > 0 ? `${picked.length} products found` : ''}
      </p>
      {picked.length > 0 ? (
        <ul className="shelves" key={aisle + wanted}>
          {picked.slice(0, shown).map((good, i) => (
            <Item key={good.id} good={good} index={i} onOpen={() => setOpen(good)} />
          ))}
        </ul>
      ) : (
        <p className="bare">
          Nothing on the US shelves matches “{term.trim()}”. That is not proof that it is safe.
        </p>
      )}
      {picked.length > shown && (
        <div className="further">
          <Button
            label={`Show more of the ${count(picked.length)}`}
            size="lg"
            onClick={() => setShown(shown + STEP * 2)}
          />
        </div>
      )}
      {words.length > 0 && recent && <Elsewhere recent={recent} words={words} />}
      <Text as="p" display="block" className="shop-note">
        Aisles go by the first danger each notice names. A product that isn’t here may still be
        recalled: check your own country’s regulator.
      </Text>
      {open && <Label key={open.id} good={open} onClose={() => setOpen(null)} />}
    </section>
  );
}
