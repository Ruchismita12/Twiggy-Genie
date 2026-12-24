'use client';

import {useEffect, useState} from 'react';

export default function ThemeToggle() {
  const [dark,setDark]=useState(false);

  useEffect(()=>{
    const sync=()=>setDark(document.documentElement.dataset.theme==='dark');
    sync();
    function onStorage(event:StorageEvent){
      if(event.key!=='twiggy-theme' && event.key!==null)return;
      document.documentElement.dataset.theme=event.newValue==='dark'?'dark':'light';
      sync();
    }
    window.addEventListener('storage',onStorage);
    return ()=>window.removeEventListener('storage',onStorage);
  },[]);

  function toggle(){
    const mode=dark?'light':'dark';
    document.documentElement.dataset.theme=mode;
    setDark(!dark);
    try{localStorage.setItem('twiggy-theme',mode)}catch{/* Private browsers may disable storage. */}
  }

  return <button type="button" role="switch" aria-checked={dark} aria-label="Dark mode"
    title={dark?'Switch to light mode':'Switch to dark mode'} className="themeSwitch" onClick={toggle}>
    <svg aria-hidden="true" viewBox="0 0 24 24">
      <circle cx="12" cy="12" r="4"/>
      <path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5"/>
    </svg>
    <svg aria-hidden="true" viewBox="0 0 24 24">
      <path d="M20.8 14A9 9 0 0 1 10 3.2 9 9 0 1 0 20.8 14Z"/>
    </svg>
  </button>;
}
