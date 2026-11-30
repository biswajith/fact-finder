import type { ReactNode } from 'react';
import styles from './PageHead.module.css';

export function PageHead({ title, sub, children }: { title: string; sub?: ReactNode; children?: ReactNode }) {
  return (
    <div className={styles.head}>
      <div className={styles.text}>
        <h1 className={styles.title}>{title}</h1>
        {sub && <div className={styles.sub}>{sub}</div>}
      </div>
      {children && <div className={styles.actions}>{children}</div>}
    </div>
  );
}
