import { Outlet } from 'react-router';
import { Header } from './Header';
import styles from './Shell.module.css';

/** The shell of the pages that belong to no bid. */
export function PlainFrame() {
  return (
    <div className={styles.app}>
      <Header />
      <main className={styles.mainPlain} id="main"><Outlet /></main>
    </div>
  );
}
