import Phaser from "phaser";

// Grade isométrica do Tiny Tactics: cada tile ocupa um quadro de 32×32 e o topo é um
// losango de 32×16. As placas baixas (grama 1, terra 12, água 33, pedra 89) têm o centro
// do topo na linha 16 do quadro.
const MEIA_LARGURA = 16;
const MEIA_ALTURA = 8;
const TOPO_DA_PLACA = 16;
const TAM = 12;

const GRAMA = 1, TERRA = 12, AGUA = 33, PEDRA = 89, ARVORE = 49, ROCHA = 64;

interface Personagem {
  chave: string;
  rotulo: string;
  i: number;
  j: number;
  quadros: number[];
  pe: number; // linha do pé dentro do quadro de 32 px
}

// i + j constante ⇒ mesma altura na tela: os quatro ficam em fila, lado a lado
const PERSONAGENS: Personagem[] = [
  { chave: "heroi", rotulo: "P", i: 4, j: 8, quadros: [0, 1, 2, 3, 4, 5, 6, 7], pe: 28 },
  { chave: "goblinA", rotulo: "A", i: 6, j: 6, quadros: [2, 3, 4, 5], pe: 31 },
  { chave: "goblinB", rotulo: "B", i: 8, j: 4, quadros: [2, 3, 4, 5], pe: 31 },
  { chave: "goblinC", rotulo: "C", i: 10, j: 2, quadros: [2, 3, 4, 5], pe: 31 },
];

function terreno(i: number, j: number): number {
  if (i <= 2 && j <= 3) return AGUA;
  if (i + j >= 11 && i + j <= 13) return TERRA;
  if ((i === 9 && j === 9) || (i === 10 && j === 9)) return PEDRA;
  return GRAMA;
}

function naTela(i: number, j: number): { x: number; y: number } {
  return { x: (i - j) * MEIA_LARGURA, y: (i + j) * MEIA_ALTURA };
}

class Comparacao extends Phaser.Scene {
  constructor() {
    super("comparacao");
  }

  preload(): void {
    this.load.spritesheet("tiles", "/assets/tinytactics/tileset.png", { frameWidth: 32, frameHeight: 32 });
    this.load.spritesheet("heroi", "/assets/tinytactics/fighter-walkingSE.png", { frameWidth: 32, frameHeight: 32 });
    for (const v of ["A", "B", "C"]) {
      this.load.spritesheet(`goblin${v}`, `/assets/goblin/goblin_${v}.png`, { frameWidth: 32, frameHeight: 32 });
    }
  }

  create(): void {
    for (let i = 0; i < TAM; i++) {
      for (let j = 0; j < TAM; j++) {
        const { x, y } = naTela(i, j);
        this.add.image(x, y, "tiles", terreno(i, j)).setOrigin(0.5, 0).setDepth(i + j);
      }
    }
    for (const [i, j, quadro] of [[2, 9, ARVORE], [1, 6, ARVORE], [11, 6, ARVORE], [7, 10, ROCHA], [5, 2, ROCHA]]) {
      const { x, y } = naTela(i, j);
      this.add.image(x, y + TOPO_DA_PLACA, "tiles", quadro).setOrigin(0.5, 0.9).setDepth(i + j + 0.5);
    }
    for (const p of PERSONAGENS) {
      const { x, y } = naTela(p.i, p.j);
      this.anims.create({
        key: `${p.chave}-andar`,
        frames: this.anims.generateFrameNumbers(p.chave, { frames: p.quadros }),
        frameRate: p.chave === "heroi" ? 10 : 6,
        repeat: -1,
      });
      this.add.sprite(x, y + TOPO_DA_PLACA, p.chave)
        .setOrigin(0.5, p.pe / 32)
        .setDepth(p.i + p.j + 0.6)
        .play(`${p.chave}-andar`);
      this.add.text(x, y - 18, p.rotulo, { fontFamily: "monospace", fontSize: "8px", color: "#ffffff" })
        .setOrigin(0.5, 1)
        .setDepth(100);
    }
    const centro = naTela(TAM / 2, TAM / 2);
    this.cameras.main.setZoom(3).centerOn(centro.x + 16, centro.y);
  }
}

new Phaser.Game({
  type: Phaser.AUTO,
  parent: "jogo",
  width: 1200,
  height: 560,
  pixelArt: true,
  backgroundColor: "#282830",
  scene: [Comparacao],
});
