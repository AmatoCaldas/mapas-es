/** Avisa quando o devicePixelRatio muda sem `resize`: janela arrastada para um monitor com outra
 *  escala (o tamanho em px de CSS fica, só o dpr muda). O matchMedia vale só para o dpr de quando foi
 *  criado, então se rearma a cada mudança. Devolve como parar de ouvir. */
export function aoMudarDpr(aviso: () => void): () => void {
  let consulta: MediaQueryList | null = null;
  const mudou = (): void => { armar(); aviso(); };
  function armar(): void {
    consulta?.removeEventListener("change", mudou);
    consulta = window.matchMedia(`(resolution: ${window.devicePixelRatio}dppx)`);
    consulta.addEventListener("change", mudou);
  }
  armar();
  return () => consulta?.removeEventListener("change", mudou);
}
