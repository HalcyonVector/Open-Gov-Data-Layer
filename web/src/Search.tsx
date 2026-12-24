import {useDeferredValue, useEffect, useMemo, useRef, useState} from 'react';
import {Button} from '@astryxdesign/core/Button';
import {Heading} from '@astryxdesign/core/Heading';
import {Text} from '@astryxdesign/core/Text';
import {TextInput} from '@astryxdesign/core/TextInput';
import {count, day} from './data';
import type {Recent, Results} from './data';
import {Out} from './Out';

const SHOWN = 8;
const fold = (text: string) => text.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase();
const EXAMPLES = ['power bank', 'heater', 'peanut', 'toy'];

export function Search({recent}: {recent: Results['recent']}) {
  const [term, setTerm] = useState('');
  const [list, setList] = useState<Recent | null>(null);
  const [isFailed, setFailed] = useState(false);
  const started = useRef(false);

  // The list is large, so it is downloaded only once someone starts to search.
  const load = () => {
    if (started.current) return;
    started.current = true;
    setFailed(false);
    fetch('./recent.json')
      .then((answer) => (answer.ok ? answer.json() : Promise.reject(new Error(String(answer.status)))))
      .then(setList)
      .catch(() => { started.current = false; setFailed(true); });
  };
  const search = (value: string) => {
    load();
    setTerm(value);
    // Keeps the search in the address, so it can be shared or reloaded.
    const words = value.trim();
    history.replaceState(null, '', words ? `?q=${encodeURIComponent(words)}#search` : location.pathname);
  };
  useEffect(() => {
    const asked = new URLSearchParams(location.search).get('q');
    if (asked) search(asked);
  }, []);

  const folded = useMemo(() => list?.rows.map((row) => fold(`${row[1]} ${row[4]}`)), [list]);
  const wanted = useDeferredValue(fold(term.trim()));
  const found = useMemo(() => {
    if (!list || !folded || wanted.length < 2) return null;
    const words = wanted.split(/\s+/);
    return list.rows.filter((_, i) => words.every((word) => folded[i].includes(word)));
  }, [list, folded, wanted]);

  const status = isFailed ? 'The list could not be loaded.'
    : wanted.length < 2 ? ''
      : !found ? 'Loading the notices…'
        : found.length === 0 ? `Nothing from the past year matches “${term.trim()}”. Try a shorter word. French notices are in French.`
          : `${count(found.length)} ${found.length === 1 ? 'notice' : 'notices'}${found.length > SHOWN ? `, newest ${SHOWN} shown` : ''}`;

  return (
    <section className="search" id="search" aria-labelledby="search-title">
      <div className="search-inner">
        <Heading level={2} id="search-title" className="small-title">Was something you own recalled?</Heading>
        <div className="search-box" onFocus={load}>
          <TextInput label={`Search ${count(recent.count)} notices from the past year`} type="search" size="lg" value={term} onChange={search}
            hasClear htmlName="q" autoComplete="off" enterKeyHint="search" width="100%" />
          <div className="examples">
            {EXAMPLES.map((example) => <Button key={example} label={example} size="lg" onClick={() => search(example)} />)}
          </div>
        </div>
        <div className="search-status" role="status">
          {status}
          {isFailed && <Button label="Try again" size="lg" onClick={load} />}
        </div>
        {found && found.length > 0 && (
          <ol className="results">
            {found.slice(0, SHOWN).map((row) => (
              <li key={row[3] + row[1]}>
                <span className="result-place">{list!.sources[row[0]]}<time dateTime={row[2]}>{day(row[2])}</time></span>
                <span className="result-title" lang={list!.sources[row[0]] === 'France' ? 'fr' : undefined}><Out href={row[3]}>{row[1]}</Out>{row[4] && <small>{row[4]}</small>}</span>
              </li>
            ))}
          </ol>
        )}
        <Text as="p" display="block" className="note">A product missing here is not proof that it is safe. Check your own country’s regulator.</Text>
      </div>
    </section>
  );
}
