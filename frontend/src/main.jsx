import React from 'react';
import { createRoot } from 'react-dom/client';
import '@fontsource-variable/inter';
import '@fontsource-variable/space-grotesk';
import '@fontsource-variable/heebo';
import './styles.css';
import App from './App.jsx';
import { PrefsProvider } from './i18n.jsx';

createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <PrefsProvider>
      <App />
    </PrefsProvider>
  </React.StrictMode>,
);
