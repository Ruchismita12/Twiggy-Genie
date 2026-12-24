import './style.css';
export const metadata={title:'Twiggy Genie — Food, on your terms',description:'Safe AI-powered food ordering'};
const initializeTheme = "try{if(localStorage.getItem('twiggy-theme')==='dark')document.documentElement.dataset.theme='dark'}catch{}";
export default function Layout({children}:{children:React.ReactNode}){
  return <html lang="en" suppressHydrationWarning>
    <head><script dangerouslySetInnerHTML={{__html:initializeTheme}}/></head>
    <body>{children}</body>
  </html>
}
