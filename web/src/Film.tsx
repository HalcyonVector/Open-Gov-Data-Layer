import { Heading } from '@astryxdesign/core/Heading';
import { Text } from '@astryxdesign/core/Text';
import { count } from './data';
import type { Results } from './data';
import { Out } from './Out';

const FIRST = 1973;
const PER_LINE = 100;

/** The whole archive as a sheet of microfiche: one frame per year, one line of print per hundred notices. */
export function Film({ data }: { data: Results }) {
  const last = Number(data.built.slice(0, 4));
  const years = Array.from({ length: last - FIRST + 1 }, (_, i) => FIRST + i);
  const total = data.holdings.reduce((sum, h) => sum + h.total, 0);
  const india = Object.fromEntries(data.holdings.find((h) => h.id === 'india_bis_recalls')!.years);
  const canada = data.holdings.find((h) => h.id === 'canada_recalls')!;
  const [year, delay] = data.fda_delay[data.fda_delay.length - 1];
  const at = (y: number) => ({ left: `${((y - FIRST) / years.length) * 100}%` });
  return (
    <section className="film-section" aria-labelledby="film-title">
      <div className="film">
        <div className="film-title">
          <Heading level={2} id="film-title" className="small-title">
            {count(total)} notices on file, {FIRST} to {last}
          </Heading>
          <span>One line is up to {PER_LINE} notices</span>
        </div>
        {data.holdings.map((h) => {
          const counts = Object.fromEntries(h.years);
          const peak = h.years.reduce((a, b) => (b[1] > a[1] ? b : a));
          return (
            <div className="reel" key={h.id}>
              <p className="reel-name">
                <Out href={h.home}>{h.name}</Out> <span>{count(h.total)}</span>
              </p>
              <div
                className="frames"
                style={{ gridTemplateColumns: `repeat(${years.length}, minmax(0, 1fr))` }}
                role="img"
                aria-label={`${h.name}: most in ${peak[0]}, with ${count(peak[1])} notices`}
              >
                {years.map((y) => (
                  <i
                    key={y}
                    title={counts[y] ? `${y}: ${count(counts[y])}` : undefined}
                    style={{ gridTemplateRows: `${Math.ceil((counts[y] ?? 0) / PER_LINE) * 4}px` }}
                  >
                    {counts[y] ? <b /> : null}
                  </i>
                ))}
              </div>
            </div>
          );
        })}
        <div className="film-years" aria-hidden="true">
          <span>{FIRST}</span>
          <span style={at(1990)}>1990</span>
          <span style={at(2010)}>2010</span>
          <span>{last}</span>
        </div>
      </div>
      <div className="readings">
        <Text as="p" display="block">
          <b>India’s list has nearly stopped.</b> The Bureau of Indian Standards lists {india[2023]}{' '}
          recall orders dated 2023, {india[2024] ?? 'none'} dated 2024, {india[2025] ?? 'none'}{' '}
          dated 2025 and {india[2026] ?? 'none'} dated 2026. It does not say why.
        </Text>
        <Text as="p" display="block">
          <b>US food recalls reach the FDA’s report {Math.round(delay)} days after they start.</b>{' '}
          That is the {year} median. Many are announced earlier by the company or in the press.
        </Text>
        <Text as="p" display="block">
          <b>Some frames mean less than they seem to.</b> Canada gives only the date of the last
          update, and {count(canada.undated)} of its notices have none. The EU reel starts in
          December 2025.
        </Text>
      </div>
    </section>
  );
}
