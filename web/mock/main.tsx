import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { defaultTheme, Provider, ToastContainer } from '@adobe/react-spectrum';
import { App } from './App';
import { Router } from './router';
import { IntakeProvider } from './store';
import { WidgetsProvider } from './widgets/store';
import './tokens.css';

function Root() {
  return (
    <Provider theme={defaultTheme} colorScheme="light" locale="en-GB" height="100%">
      <Router>
        <IntakeProvider>
          <WidgetsProvider>
            <App />
          </WidgetsProvider>
        </IntakeProvider>
      </Router>
      <ToastContainer />
    </Provider>
  );
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <Root />
  </StrictMode>,
);
