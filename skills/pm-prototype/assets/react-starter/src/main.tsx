import React from 'react';
import ReactDOM from 'react-dom/client';
import App from './App';
import { ErrorBoundary } from './components/ErrorBoundary';
import { UseCaseInspectionProvider } from './components/UseCaseBadge';
import './index.css';

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <ErrorBoundary>
      <UseCaseInspectionProvider>
        <App />
      </UseCaseInspectionProvider>
    </ErrorBoundary>
  </React.StrictMode>,
);
