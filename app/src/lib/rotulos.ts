// Transforma os códigos do vocabulário em texto bonito: "off_white" -> "Off-white".
const ESPECIAIS: Record<string, string> = {
  off_white: 'Off-white', algodao: 'Algodão', trico_la: 'Tricô/lã', seda_cetim: 'Seda/cetim',
  tule_renda: 'Tule/renda', couro_sintetico: 'Couro sintético', poliester: 'Poliéster', nao_sei: 'Não sei',
  lilas: 'Lilás', poa: 'Poá', geometrica: 'Geométrica', intermediaria: 'Intermediária', basico: 'Básico',
  romantico: 'Romântico', classico: 'Clássico', estagio: 'Estágio', praia_piscina: 'Praia/piscina',
  nao_se_aplica: 'Não se aplica', calca: 'Calça', cardiga: 'Cardigã', tenis: 'Tênis', sandalia: 'Sandália',
  macacao: 'Macacão', maio: 'Maiô', biquini: 'Biquíni', oculos: 'Óculos', chapeu_bone: 'Chapéu/boné',
  lenco: 'Lenço', acima_da_cintura: 'Acima da cintura', quase_no_chao: 'Quase no chão', media: 'Média',
  calcado: 'Calçado', peca_unica: 'Peça única', acessorio: 'Acessório',
};

export function rotulo(codigo: string | null | undefined): string {
  if (!codigo) return '—';
  if (ESPECIAIS[codigo]) return ESPECIAIS[codigo];
  const t = codigo.replace(/_/g, ' ');
  return t.charAt(0).toUpperCase() + t.slice(1);
}

export const STATUS_TEXTO: Record<string, string> = {
  salvando: 'Salvando foto…',
  processando: 'A IA está lendo a foto…',
  em_revisao: 'Pronta para você conferir',
  ativa: 'No armário',
  arquivada: 'Arquivada',
  erro: 'Deu erro',
};
