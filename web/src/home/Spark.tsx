import { useId } from 'react';
import styles from './Home.module.css';

/** The mark of what code or the assistant wrote for you: a four-point sparkle in the violet to blue gradient. */
export function Spark({ size = 14, white }: { size?: number; white?: boolean }) {
  const id = useId();
  return (
    <svg className={styles.spark} width={size} height={size} viewBox="0 0 24 24" aria-hidden>
      <defs><linearGradient id={id} x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor="#8b5cf6" /><stop offset="1" stopColor="#3b82f6" /></linearGradient></defs>
      <path d="M12 1.5c.6 5.6 4.9 9.9 10.5 10.5-5.6.6-9.9 4.9-10.5 10.5C11.4 16.9 7.1 12.6 1.5 12 7.1 11.4 11.4 7.1 12 1.5z" fill={white ? '#fff' : `url(#${id})`} />
    </svg>
  );
}
