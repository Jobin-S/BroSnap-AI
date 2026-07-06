import React from 'react';import{createRoot}from'react-dom/client';import{QueryClient,QueryClientProvider}from'@tanstack/react-query';import{BrowserRouter}from'react-router-dom';import App from'./App';import BackendGate from'./BackendGate';import'./styles.css';import'./offline.css';
const client=new QueryClient({defaultOptions:{queries:{refetchOnWindowFocus:false,retry:1}}});
createRoot(document.getElementById('root')!).render(<React.StrictMode><BackendGate><QueryClientProvider client={client}><BrowserRouter><App/></BrowserRouter></QueryClientProvider></BackendGate></React.StrictMode>)
