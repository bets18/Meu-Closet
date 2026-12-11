import { Image } from 'expo-image';
import { router, useFocusEffect } from 'expo-router';
import { useCallback, useState } from 'react';
import { ActivityIndicator, FlatList, Pressable, StyleSheet, Text, View } from 'react-native';

import { LookEmpilhado } from '@/components/look';
import { Botao } from '@/components/ui';
import { api, fonteFoto, type Look } from '@/lib/api';
import { cor } from '@/lib/tema';

// Looks aprovados, com a imagem no manequim.
export default function Looks() {
  const [looks, setLooks] = useState<Look[] | null>(null);
  const [erro, setErro] = useState('');

  const carregar = useCallback(() => {
    api.looks().then((l) => { setLooks(l); setErro(''); })
      .catch((e) => setErro(e.message === 'Network request failed' ? 'Sem conexão com o servidor' : e.message));
  }, []);
  useFocusEffect(carregar);

  if (!looks) return <Text style={st.vazio}>{erro || 'Carregando…'}</Text>;

  return (
    <FlatList
      data={looks}
      numColumns={2}
      keyExtractor={(l) => String(l.id)}
      style={{ backgroundColor: cor.fundo }}
      contentContainerStyle={{ padding: 8, flexGrow: 1 }}
      ListHeaderComponent={
        <View style={{ flexDirection: 'row', gap: 8, margin: 4, marginBottom: 8 }}>
          <Botao titulo="+ Pedir um look" estilo={{ flex: 1 }} onPress={() => router.push('/look/novo')} />
          <Botao titulo="Meu manequim" tipo="contorno" onPress={() => router.push('/manequim')} />
        </View>
      }
      ListEmptyComponent={<Text style={st.vazio}>Os looks que você aprovar ficam aqui.</Text>}
      renderItem={({ item }) => (
        <Pressable style={st.celula} onPress={() => router.push(`/look/${item.id}`)}>
          <View style={st.foto}>
            {item.imagem ? (
              <Image source={fonteFoto(item.imagem)} style={{ flex: 1 }} contentFit="cover" />
            ) : item.imagem_status === 'pendente' ? (
              <ActivityIndicator color={cor.destaque} style={{ flex: 1 }} />
            ) : (
              <View style={{ flex: 1, justifyContent: 'center' }}>
                <LookEmpilhado pecas={item.pecas} largura={48} />
              </View>
            )}
          </View>
          <Text style={st.nome} numberOfLines={1}>{item.nome ?? 'Look'}</Text>
        </Pressable>
      )}
    />
  );
}

const st = StyleSheet.create({
  celula: { width: '50%', padding: 4 },
  foto: { aspectRatio: 3 / 4, borderRadius: 14, overflow: 'hidden', backgroundColor: cor.fundoFoto },
  nome: { fontSize: 14, color: cor.texto, textAlign: 'center', marginTop: 4 },
  vazio: { padding: 24, color: cor.textoSuave, textAlign: 'center' },
});
