import { Image } from 'expo-image';
import { router, useFocusEffect, useLocalSearchParams } from 'expo-router';
import { useHeaderHeight } from 'expo-router/react-navigation';
import { useCallback, useRef, useState } from 'react';
import { ActivityIndicator, Alert, Platform, ScrollView, StyleSheet, Text, View } from 'react-native';

import { LookEmpilhado } from '@/components/look';
import { Botao } from '@/components/ui';
import { api, fonteFoto, type Look } from '@/lib/api';
import { rotulo } from '@/lib/rotulos';
import { cor } from '@/lib/tema';

// Look aprovado: a imagem no manequim (gerada em segundo plano) e as peças.
export default function VerLook() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const [look, setLook] = useState<Look | null>(null);
  const [erro, setErro] = useState('');
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const alturaCabecalho = useHeaderHeight();
  const topo = Platform.OS === 'ios' ? alturaCabecalho : 0;

  const carregar = useCallback(async () => {
    try {
      const l = await api.look(Number(id));
      setLook(l);
      setErro('');
      if (l.imagem_status === 'pendente') timer.current = setTimeout(carregar, 4000);
    } catch (e: any) {
      setErro(e.message);
    }
  }, [id]);

  useFocusEffect(useCallback(() => {
    carregar();
    return () => { if (timer.current) clearTimeout(timer.current); };
  }, [carregar]));

  function refazer() {
    Alert.alert('Refazer a imagem?', 'Gasta crédito do Gemini (uns US$ 0,04).', [
      { text: 'Cancelar', style: 'cancel' },
      { text: 'Refazer', onPress: () => api.refazerImagemLook(Number(id)).then(carregar)
        .catch((e) => Alert.alert('Não deu', e.message)) },
    ]);
  }

  if (!look) return <Text style={[st.sub, { padding: 24, marginTop: topo }]}>{erro || 'Carregando…'}</Text>;

  return (
    <ScrollView style={{ backgroundColor: cor.fundo }} contentContainerStyle={{ padding: 16, paddingTop: 16 + topo, gap: 12 }}>
      <Text style={st.nome}>{look.nome ?? 'Look'}</Text>
      {(look.pedido_texto || look.ocasiao || look.clima) && (
        <Text style={st.sub}>
          {[look.pedido_texto, look.ocasiao && rotulo(look.ocasiao), look.clima && rotulo(look.clima)].filter(Boolean).join(' · ')}
        </Text>
      )}

      {look.imagem_status === 'pronta' && look.imagem ? (
        <Image source={fonteFoto(look.imagem)} style={st.imagem} contentFit="cover" />
      ) : look.imagem_status === 'erro' ? (
        <View style={[st.imagem, st.centro]}>
          <Text style={st.sub}>A imagem deu erro: {look.imagem_erro}</Text>
          <Botao titulo="Tentar de novo" tipo="texto" onPress={() => api.aprovarLook(look.id).then(carregar)} />
        </View>
      ) : (
        <View style={[st.imagem, st.centro]}>
          <ActivityIndicator color={cor.destaque} />
          <Text style={st.sub}>Vestindo o manequim… (leva uns 30 segundos)</Text>
        </View>
      )}

      {look.imagem_status === 'pronta' && (
        <View style={{ flexDirection: 'row', gap: 8 }}>
          <Botao titulo="Refazer imagem" tipo="contorno" estilo={{ flex: 1 }} onPress={refazer} />
          <Botao titulo="Meu manequim" tipo="texto" onPress={() => router.push('/manequim')} />
        </View>
      )}
      {!!look.dica && <Text style={st.dica}>{look.dica}</Text>}
      <Text style={st.rotulo}>Peças</Text>
      <LookEmpilhado pecas={look.pecas} largura={110} />
    </ScrollView>
  );
}

const st = StyleSheet.create({
  nome: { fontSize: 22, fontWeight: '700', color: cor.texto },
  sub: { fontSize: 13, color: cor.textoSuave, textAlign: 'center' },
  dica: { fontSize: 15, color: cor.texto },
  rotulo: { fontSize: 14, fontWeight: '600', color: cor.texto },
  imagem: { width: '100%', aspectRatio: 3 / 4, borderRadius: 16, backgroundColor: cor.fundoSuave },
  centro: { alignItems: 'center', justifyContent: 'center', gap: 8, padding: 16 },
});
