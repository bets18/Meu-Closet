import { router, useFocusEffect } from 'expo-router';
import { useCallback, useState } from 'react';
import { Alert, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';

import { Botao, FotoPeca } from '@/components/ui';
import { api, type AnaliseShop } from '@/lib/api';
import { cor } from '@/lib/tema';

const PRIORIDADE = { alta: 'Vale muito', media: 'Vale a pena', baixa: 'Se sobrar' } as const;

// Shop: a estilista olha o armário e diz o que vale comprar (só sugere; não compra nada).
export default function Shop() {
  const [analise, setAnalise] = useState<AnaliseShop | null | undefined>(undefined);
  const [pensando, setPensando] = useState(false);

  useFocusEffect(useCallback(() => {
    api.shop().then(setAnalise).catch(() => setAnalise(null));
  }, []));

  async function analisar() {
    setPensando(true);
    try {
      setAnalise(await api.analisarShop());
    } catch (e: any) {
      Alert.alert('Não deu para analisar', e.message);
    } finally {
      setPensando(false);
    }
  }

  return (
    <ScrollView style={{ backgroundColor: cor.fundo }} contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 48 }}>
      <Text style={st.titulo}>O que falta no seu armário</Text>
      <Text style={st.sub}>
        A estilista olha as suas peças e diz o que mais aumentaria as combinações. Ela só sugere, sem marca e sem preço.
      </Text>
      <Botao titulo={analise ? 'Analisar de novo' : 'Analisar meu armário'} carregando={pensando} onPress={analisar} />
      {pensando && <Text style={st.sub}>Olhando o seu armário…</Text>}
      {analise && (
        <Text style={st.sub}>Última análise: {analise.criada_em.slice(0, 10).split('-').reverse().join('/')}</Text>
      )}

      {analise?.itens.map((i, n) => (
        <View key={n} style={st.cartao}>
          <View style={st.cabeca}>
            <Text style={st.nome}>{i.peca}</Text>
            <Text style={[st.selo, i.prioridade === 'alta' && st.seloAlta]}>{PRIORIDADE[i.prioridade]}</Text>
          </View>
          {!!i.por_que && <Text style={st.texto}>{i.por_que}</Text>}
          {i.pecas.length > 0 && (
            <>
              <Text style={st.sub}>Combina com:</Text>
              <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 8 }}>
                {i.pecas.map((p) => (
                  <Pressable key={p.id} onPress={() => router.push(`/peca/${p.id}`)}>
                    <FotoPeca peca={p} modoIA semAviso estilo={{ width: 70 }} />
                  </Pressable>
                ))}
              </ScrollView>
            </>
          )}
        </View>
      ))}
    </ScrollView>
  );
}

const st = StyleSheet.create({
  titulo: { fontSize: 22, fontWeight: '700', color: cor.texto },
  sub: { fontSize: 13, color: cor.textoSuave },
  texto: { fontSize: 15, color: cor.texto },
  cartao: { gap: 8, padding: 12, borderRadius: 16, borderWidth: 1, borderColor: cor.borda },
  cabeca: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  nome: { flex: 1, fontSize: 17, fontWeight: '700', color: cor.texto },
  selo: { fontSize: 12, color: cor.textoSuave, backgroundColor: cor.fundoSuave, paddingHorizontal: 8, paddingVertical: 3,
    borderRadius: 999, overflow: 'hidden' },
  seloAlta: { color: '#fff', backgroundColor: cor.destaque },
});
