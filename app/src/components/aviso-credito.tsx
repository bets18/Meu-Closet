import { useEffect, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { api, type Orcamento } from '@/lib/api';
import { cor } from '@/lib/tema';

const data = (iso: string) => iso.split('-').reverse().slice(0, 2).join('/');

/** Faixa que aparece quando o crédito de IA do mês está no fim (trava de US$ 6 / US$ 8,50). */
export function AvisoCredito({ orcamento }: { orcamento?: Orcamento | null }) {
  const [o, setO] = useState<Orcamento | null>(orcamento ?? null);
  useEffect(() => {
    if (orcamento !== undefined) setO(orcamento);
    else api.gastos().then((g) => setO(g.orcamento)).catch(() => {});
  }, [orcamento]);
  if (!o || !o.fotos_pecas_pausadas) return null;
  const quando = data(o.retoma_em);
  return (
    <View style={st.faixa}>
      <Text style={st.titulo}>Crédito de IA do mês quase no fim</Text>
      <Text style={st.texto}>
        {o.imagens_look_pausadas
          ? `Imagens pausadas até ${quando} (fotos das peças e looks no manequim). Fichas das peças e sugestões de look continuam.`
          : `Fotos das peças no manequim pausadas até ${quando}: as peças entram com a sua foto. Fichas, sugestões e imagens de look continuam.`}
      </Text>
    </View>
  );
}

const st = StyleSheet.create({
  faixa: { backgroundColor: '#FFF4E5', borderRadius: 12, padding: 12, gap: 4, borderWidth: 1, borderColor: '#F5C77E' },
  titulo: { fontWeight: '700', color: '#8A5300' },
  texto: { color: cor.texto, fontSize: 13 },
});
