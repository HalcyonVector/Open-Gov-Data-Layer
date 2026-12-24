import {StrictMode} from 'react';
import {Link} from '@astryxdesign/core/Link';
import {Theme} from '@astryxdesign/core/theme';
import {noticeTheme} from './themes/notice/notice.js';
import type {Results} from './data';
import {Film} from './Film';
import {Footer} from './Footer';
import {Ledger} from './Ledger';
import {Search} from './Search';
import {Table} from './Table';

/** The whole page. The build renders it to HTML and the browser takes over from there, so both must use this. */
export const Page = ({data}: {data: Results}) => (
  <StrictMode>
    <Theme theme={noticeTheme} mode="light">
      <a className="skip" href="#main">Skip to content</a>
      <header className="top">
        <Link href="#main" color="inherit" className="wordmark">Open Gov Data Layer</Link>
        <Link href="#search" color="inherit">Search recalls</Link>
      </header>
      <main id="main">
        <Table data={data} />
        <Search recent={data.recent} />
        <Film data={data} />
        <Ledger pairs={data.pairs} />
      </main>
      <Footer data={data} />
    </Theme>
  </StrictMode>
);
