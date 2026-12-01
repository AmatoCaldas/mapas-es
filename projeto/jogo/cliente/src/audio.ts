/** Áudio do MAPAS, todo sintetizado com WebAudio (nenhum arquivo de som para baixar).
 *
 *   som.tocar("golpe")          efeito curto
 *   som.musica("menu")          trilha procedural em laço ("menu" | "jogo" | null para parar)
 *
 * O navegador só deixa tocar depois de um gesto do usuário: até lá tudo é ignorado e a
 * música pedida fica guardada para começar no primeiro clique/tecla. Volumes vêm da config. */
import { aoMudarConfig, config, salvarConfig } from "./config";

export type NomeSom =
  | "clique" | "hover" | "carta" | "golpe" | "cura" | "escudo" | "passo" | "bau" | "moeda"
  | "nivel" | "vitoria" | "derrota" | "alerta" | "turno" | "erro"
  // mochila: couro, fivela e madeira (RE4) — pegar a peça, encaixar na grade, girar, combinar
  | "pegar" | "encaixar" | "girar" | "combinar";
export type NomeMusica = "menu" | "jogo";

interface OpcoesTom { tipo?: OscillatorType; vol?: number; ate?: number; ataque?: number; }
interface OpcoesRuido { vol?: number; filtro?: BiquadFilterType; freq?: number; ate?: number; q?: number; }

const INTERVALO_MIN_MS: Partial<Record<NomeSom, number>> = { hover: 45, passo: 60, clique: 30, girar: 70, pegar: 40 };
const hz = (midi: number) => 440 * 2 ** ((midi - 69) / 12);
const curva = (v: number) => v * v;            // volume perceptual: o deslizante "meio" soa como meio

/** Ferramentas de síntese presas a um instante e a uma saída. */
class Sintese {
  constructor(private ctx: AudioContext, private saida: AudioNode, private ruidoBranco: AudioBuffer) {}

  tom(freq: number, inicio: number, dur: number, o: OpcoesTom = {}): void {
    const t = this.ctx.currentTime + inicio;
    const osc = this.ctx.createOscillator();
    const g = this.ctx.createGain();
    osc.type = o.tipo ?? "square";
    osc.frequency.setValueAtTime(freq, t);
    if (o.ate) osc.frequency.exponentialRampToValueAtTime(o.ate, t + dur);
    const ataque = o.ataque ?? 0.005;
    g.gain.setValueAtTime(0.0001, t);
    g.gain.exponentialRampToValueAtTime(o.vol ?? 0.15, t + ataque);
    g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
    osc.connect(g).connect(this.saida);
    osc.start(t);
    osc.stop(t + dur + 0.02);
  }

  ruido(inicio: number, dur: number, o: OpcoesRuido = {}): void {
    const t = this.ctx.currentTime + inicio;
    const fonte = this.ctx.createBufferSource();
    fonte.buffer = this.ruidoBranco;
    const filtro = this.ctx.createBiquadFilter();
    filtro.type = o.filtro ?? "lowpass";
    filtro.frequency.setValueAtTime(o.freq ?? 2000, t);
    if (o.ate) filtro.frequency.exponentialRampToValueAtTime(o.ate, t + dur);
    filtro.Q.value = o.q ?? 0.8;
    const g = this.ctx.createGain();
    g.gain.setValueAtTime(o.vol ?? 0.3, t);
    g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
    fonte.connect(filtro).connect(g).connect(this.saida);
    fonte.start(t, Math.random() * 0.5);
    fonte.stop(t + dur + 0.02);
  }

  arpejo(freqs: number[], passo: number, dur: number, o: OpcoesTom): void {
    freqs.forEach((f, i) => this.tom(f, i * passo, dur, o));
  }
}

const RECEITAS: Record<NomeSom, (s: Sintese) => void> = {
  clique: (s) => s.tom(720, 0, 0.06, { vol: 0.12, ate: 980 }),
  hover: (s) => s.tom(1450, 0, 0.035, { tipo: "triangle", vol: 0.06 }),
  carta: (s) => { s.ruido(0, 0.13, { filtro: "bandpass", freq: 900, ate: 3600, q: 1.4, vol: 0.4 }); s.tom(520, 0.05, 0.08, { tipo: "triangle", vol: 0.1, ate: 780 }); },
  golpe: (s) => { s.ruido(0, 0.18, { freq: 2600, ate: 260, vol: 0.55 }); s.tom(150, 0, 0.2, { tipo: "sine", vol: 0.55, ate: 42 }); },
  cura: (s) => { s.arpejo([523.25, 659.25, 783.99, 1046.5], 0.07, 0.3, { tipo: "sine", vol: 0.16 }); s.tom(2093, 0.25, 0.35, { tipo: "triangle", vol: 0.04 }); },
  escudo: (s) => { s.tom(330, 0, 0.28, { vol: 0.09, ate: 318 }); s.tom(497, 0, 0.32, { tipo: "triangle", vol: 0.1 }); s.ruido(0, 0.09, { filtro: "highpass", freq: 4200, vol: 0.22 }); },
  passo: (s) => s.ruido(0, 0.06, { freq: 650, vol: 0.28 }),
  bau: (s) => { s.tom(105, 0, 0.24, { tipo: "sawtooth", vol: 0.07, ate: 168 }); s.arpejo([1318.5, 1568, 2093], 0.06, 0.22, { tipo: "triangle", vol: 0.09 }); },
  moeda: (s) => { s.tom(988, 0, 0.08, { vol: 0.1 }); s.tom(1319, 0.07, 0.28, { vol: 0.1 }); },
  nivel: (s) => { s.arpejo([523.25, 659.25, 783.99, 1046.5], 0.08, 0.14, { vol: 0.08 }); s.tom(1318.5, 0.32, 0.5, { vol: 0.09 }); },
  vitoria: (s) => {
    s.arpejo([523.25, 523.25, 523.25, 698.46], 0.13, 0.12, { vol: 0.1 });
    s.tom(880, 0.52, 0.7, { vol: 0.11 }); s.tom(659.25, 0.52, 0.7, { tipo: "triangle", vol: 0.1 }); s.tom(523.25, 0.52, 0.8, { tipo: "triangle", vol: 0.1 });
  },
  derrota: (s) => s.arpejo([392, 349.23, 311.13, 261.63], 0.24, 0.42, { tipo: "triangle", vol: 0.16 }),
  alerta: (s) => { s.tom(880, 0, 0.09, { vol: 0.12 }); s.tom(880, 0.15, 0.09, { vol: 0.12 }); },
  turno: (s) => { s.tom(660, 0, 0.12, { tipo: "triangle", vol: 0.14 }); s.tom(990, 0.1, 0.24, { tipo: "triangle", vol: 0.12 }); },
  erro: (s) => s.tom(196, 0, 0.18, { vol: 0.1, ate: 147 }),
  // levantar a peça: roçar de couro (ruído grave subindo) e um toque abafado
  pegar: (s) => { s.ruido(0, 0.09, { filtro: "bandpass", freq: 420, ate: 1300, q: 1.1, vol: 0.32 }); s.tom(240, 0.01, 0.07, { tipo: "triangle", vol: 0.08, ate: 300 }); },
  // assentar na grade: "toc" de madeira seco e o clique da fivela
  encaixar: (s) => { s.tom(190, 0, 0.09, { tipo: "sine", vol: 0.3, ate: 120 }); s.ruido(0, 0.035, { filtro: "highpass", freq: 3200, vol: 0.18 }); s.tom(1760, 0.035, 0.03, { tipo: "square", vol: 0.04 }); },
  // girar 90°: chiado curto que sobe, como a peça raspando no forro
  girar: (s) => { s.ruido(0, 0.07, { filtro: "bandpass", freq: 900, ate: 2400, q: 2.2, vol: 0.2 }); s.tom(520, 0, 0.06, { tipo: "triangle", vol: 0.05, ate: 700 }); },
  // combinar: pilão moendo erva + brilho de alquimia (duas notas que se encontram)
  combinar: (s) => {
    s.ruido(0, 0.16, { filtro: "lowpass", freq: 700, ate: 300, vol: 0.3 });
    s.tom(392, 0.08, 0.22, { tipo: "triangle", vol: 0.09, ate: 523.25 }); s.tom(659.25, 0.08, 0.22, { tipo: "triangle", vol: 0.07, ate: 523.25 });
    s.arpejo([1046.5, 1318.5, 1568], 0.05, 0.18, { tipo: "sine", vol: 0.07 });
  },
};

// ----------------------------------------------------------------------------- música
/** Partitura procedural: acordes por compasso (MIDI), andamento e camadas. */
interface Partitura { bpm: number; acordes: number[][]; arpejo: boolean; sinos: number; escala: number[]; volume: number; }

const PARTITURAS: Record<NomeMusica, Partitura> = {
  // lá menor, cantiga de taverna à noite: i–VI–III–VII–i–VI–iv–V
  menu: {
    bpm: 76, arpejo: true, sinos: 0.35, volume: 1,
    acordes: [[57, 60, 64], [53, 57, 60], [48, 52, 55], [55, 59, 62], [57, 60, 64], [53, 57, 60], [50, 53, 57], [52, 56, 59]],
    escala: [69, 72, 74, 76, 79, 81, 84],
  },
  // ré menor, mais lento e grave: deixa espaço para os efeitos da partida
  jogo: {
    bpm: 62, arpejo: false, sinos: 0.22, volume: 0.75,
    acordes: [[50, 53, 57], [46, 50, 53], [53, 57, 60], [48, 52, 55]],
    escala: [62, 65, 67, 69, 72, 74],
  },
};
const PASSOS_POR_COMPASSO = 8;   // colcheias
const ANTECEDENCIA_S = 0.3;

class Trilha {
  private saida: GainNode;
  private passo = 0;
  private proximo: number;
  private relogio: number;

  constructor(private ctx: AudioContext, destino: AudioNode, private p: Partitura) {
    this.saida = ctx.createGain();
    this.saida.gain.setValueAtTime(0.0001, ctx.currentTime);
    this.saida.gain.exponentialRampToValueAtTime(p.volume, ctx.currentTime + 1.5);   // entra em fade
    this.saida.connect(destino);
    this.proximo = ctx.currentTime + 0.1;
    this.relogio = window.setInterval(() => this.agendar(), 60);
  }

  parar(): void {
    const t = this.ctx.currentTime;
    this.saida.gain.cancelScheduledValues(t);
    this.saida.gain.setValueAtTime(Math.max(this.saida.gain.value, 0.0001), t);
    this.saida.gain.exponentialRampToValueAtTime(0.0001, t + 0.8);
    window.setTimeout(() => { window.clearInterval(this.relogio); this.saida.disconnect(); }, 900);
  }

  private agendar(): void {
    const colcheia = 60 / this.p.bpm / 2;
    while (this.proximo < this.ctx.currentTime + ANTECEDENCIA_S) {
      this.tocarPasso(this.passo, this.proximo, colcheia);
      this.proximo += colcheia;
      this.passo++;
    }
  }

  private tocarPasso(passo: number, t: number, colcheia: number): void {
    const n = passo % PASSOS_POR_COMPASSO;
    const acorde = this.p.acordes[Math.floor(passo / PASSOS_POR_COMPASSO) % this.p.acordes.length];
    const compasso = colcheia * PASSOS_POR_COMPASSO;
    if (n === 0) for (const m of acorde) this.nota(hz(m), t, compasso * 1.05, "triangle", 0.035, 0.5, 900);
    if (n === 0 || n === 4) this.nota(hz(acorde[0] - 12), t, colcheia * 3.5, "sine", 0.12, 0.02);
    if (this.p.arpejo) {
      const ordem = [0, 1, 2, 1, 2, 0, 1, 2];
      this.nota(hz(acorde[ordem[n]] + 12), t, colcheia * 1.6, "triangle", 0.03, 0.005, 2400);
    }
    if (n % 2 === 0 && Math.random() < this.p.sinos) {
      const m = this.p.escala[Math.floor(Math.random() * this.p.escala.length)];
      this.nota(hz(m), t, 1.4, "sine", 0.045, 0.005);
      this.nota(hz(m + 12), t, 0.6, "sine", 0.012, 0.005);   // brilho de sino
    }
  }

  private nota(freq: number, t: number, dur: number, tipo: OscillatorType, vol: number, ataque: number, corte = 0): void {
    const osc = this.ctx.createOscillator();
    const g = this.ctx.createGain();
    osc.type = tipo;
    osc.frequency.value = freq;
    g.gain.setValueAtTime(0.0001, t);
    g.gain.exponentialRampToValueAtTime(vol, t + ataque);
    g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
    let cadeia: AudioNode = osc.connect(g);
    if (corte) {
      const f = this.ctx.createBiquadFilter();
      f.type = "lowpass";
      f.frequency.value = corte;
      cadeia = cadeia.connect(f);
    }
    cadeia.connect(this.saida);
    osc.start(t);
    osc.stop(t + dur + 0.05);
  }
}

// ----------------------------------------------------------------------------- mesa de som
class MesaDeSom {
  private ctx: AudioContext | null = null;
  private mestre!: GainNode;
  private efeitos!: GainNode;
  private trilha!: GainNode;
  private ruidoBranco!: AudioBuffer;
  private pedida: NomeMusica | null = null;
  private tocando: { nome: NomeMusica; trilha: Trilha } | null = null;
  private ultimoTique = new Map<NomeSom, number>();

  constructor() {
    const liberar = () => {
      window.removeEventListener("pointerdown", liberar, true);
      window.removeEventListener("keydown", liberar, true);
      this.ligar();
    };
    window.addEventListener("pointerdown", liberar, true);
    window.addEventListener("keydown", liberar, true);
    aoMudarConfig(() => this.aplicarVolumes());
  }

  /** Toca um efeito (ignorado em silêncio antes do 1º gesto ou com o som desligado). */
  tocar(nome: NomeSom): void {
    if (!this.ctx || this.ctx.state !== "running" || config().mudo || config().volumeEfeitos === 0) return;
    const agora = performance.now();
    if (agora - (this.ultimoTique.get(nome) ?? 0) < (INTERVALO_MIN_MS[nome] ?? 0)) return;
    this.ultimoTique.set(nome, agora);
    RECEITAS[nome](new Sintese(this.ctx, this.efeitos, this.ruidoBranco));
  }

  /** Troca a trilha (com fade). Pedida antes do 1º gesto, começa assim que o áudio for liberado. */
  musica(nome: NomeMusica | null): void {
    this.pedida = nome;
    if (!this.ctx || this.tocando?.nome === nome) return;
    this.tocando?.trilha.parar();
    this.tocando = nome ? { nome, trilha: new Trilha(this.ctx, this.trilha, PARTITURAS[nome]) } : null;
  }

  alternarMudo(): boolean {
    salvarConfig({ mudo: !config().mudo });
    return config().mudo;
  }

  private ligar(): void {
    if (this.ctx) return;
    const Ctx = window.AudioContext ?? (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
    if (!Ctx) return;                                 // navegador sem WebAudio: o jogo segue mudo
    this.ctx = new Ctx();
    this.mestre = this.ctx.createGain();
    this.efeitos = this.ctx.createGain();
    this.trilha = this.ctx.createGain();
    const compressor = this.ctx.createDynamicsCompressor();   // evita estourar quando vários sons somam
    this.efeitos.connect(this.mestre);
    this.trilha.connect(this.mestre);
    this.mestre.connect(compressor).connect(this.ctx.destination);
    this.ruidoBranco = this.ctx.createBuffer(1, this.ctx.sampleRate, this.ctx.sampleRate);
    const dados = this.ruidoBranco.getChannelData(0);
    for (let i = 0; i < dados.length; i++) dados[i] = Math.random() * 2 - 1;
    this.aplicarVolumes();
    void this.ctx.resume();
    const pedida = this.pedida;
    this.pedida = null;
    this.musica(pedida);
  }

  private aplicarVolumes(): void {
    if (!this.ctx) return;
    const c = config();
    const t = this.ctx.currentTime;
    this.mestre.gain.setTargetAtTime(c.mudo ? 0 : 1, t, 0.05);
    this.efeitos.gain.setTargetAtTime(curva(c.volumeEfeitos), t, 0.05);
    this.trilha.gain.setTargetAtTime(curva(c.volumeMusica) * 0.8, t, 0.05);
  }
}

export const som = new MesaDeSom();
