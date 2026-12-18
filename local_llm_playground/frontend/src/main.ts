import { mount } from 'svelte'
import './app.css'
import './themes.css'
import App from './live/Live.svelte'

mount(App, { target: document.getElementById('app')! })
