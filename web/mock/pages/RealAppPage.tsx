import { PageHead } from '../ui/PageHead';
import page from '../ui/Page.module.css';

/** A page that is built in the real app: the mock keeps its place in the menu, not its content. */
function realAppPage(title: string, what: string) {
  return function RealAppPage() {
    return (
      <div className={page.page}>
        <PageHead title={title} sub={what} />
        <div className={page.card}>
          <p>This page is already built in the real app and is unchanged by this design. The mock keeps only its place in the menu.</p>
          <p className={page.muted}>Open it in the app on port 8765 to see it.</p>
        </div>
      </div>
    );
  };
}

export const MatrixPage = realAppPage('Compliance matrix', 'Every requirement the buyer set, and where the response answers it.');
