import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { defaultTheme, Provider, ToastContainer } from '@adobe/react-spectrum';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { BrowserRouter, useHref, useNavigate } from 'react-router';
import { App } from './App';
import './tokens.css';

const queries = new QueryClient({ defaultOptions: { queries: { retry: false, refetchOnWindowFocus: false } } });

/** Spectrum's links and rows go through the router, so a link is a route change and not a page load. */
function Themed() {
  const navigate = useNavigate();
  return (
    <Provider theme={defaultTheme} colorScheme="light" locale="en-GB" height="100%" router={{ navigate: (to) => void navigate(to), useHref }}>
      <App />
      <ToastContainer />
    </Provider>
  );
}

const root = document.getElementById('root');
if (!root) throw new Error('index.html has no #root');
createRoot(root).render(
  <StrictMode>
    <QueryClientProvider client={queries}>
      <BrowserRouter>
        <Themed />
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
);
