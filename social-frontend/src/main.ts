import { mount } from "svelte";
import "./app.css";
import App from "./App.svelte";

// Prevent Anki's unlayered webview.css from overriding Tailwind v4 @layer utilities
document
  .querySelectorAll('link[rel="stylesheet"][href*="/_anki/"]')
  .forEach((el) => el.remove());

mount(App, { target: document.getElementById("app")! });
