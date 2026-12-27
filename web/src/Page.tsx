import { StrictMode } from 'react';
import { Theme } from '@astryxdesign/core/theme';
import { noticeTheme } from './themes/notice/notice.js';
import type { Results } from './data';
import { Film } from './Film';
import { Footer } from './Footer';
import { Ledger } from './Ledger';
import { Shop } from './Shop';
import { Table } from './Table';

/** The whole page. The build renders it to HTML and the browser takes over from there, so both must use this. */
export const Page = ({ data }: { data: Results }) => (
  <StrictMode>
    <Theme theme={noticeTheme} mode="light">
      <a className="skip" href="#main">
        Skip to content
      </a>
      <main id="main">
        <Shop data={data} />
        <Table data={data} />
        <div className="backroom">
          <Ledger pairs={data.pairs} />
          <Film data={data} />
        </div>
      </main>
      <Footer data={data} />
    </Theme>
  </StrictMode>
);
