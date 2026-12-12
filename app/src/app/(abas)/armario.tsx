import { router, useFocusEffect } from 'expo-router';
import { useCallback, useState } from 'react';
import { FlatList, Pressable, RefreshControl, ScrollView, StyleSheet, Text, View } from 'react-native';

import { Chip, FotoPeca } from '@/components/ui';
import { api, type Peca, type Vocabulario } from '@/lib/api';
import { rotulo } from '@/lib/rotulos';
import { cor } from '@/lib/tema';

const ORDENS = [
  { id: 'recentes', nome: 'Recentes' },
  { id: 'mais_usadas', nome: 'Mais usadas' },
  { id: 'esquecidas', nome: 'Esquecidas' },
];

export default function Armario() {
  const [pecas, setPecas] = useState<Peca[]>([]);
  const [vocab, setVocab] = useState<Vocabulario | null>(null);
  const [pendentes, setPendentes] = useState(0);
  const [lendo, setLendo] = useState(0); // peças que a IA ainda está lendo
  const [papel, setPapel] = useState<string>();
  const [corFiltro, setCorFiltro] = useState<string>();
  const [ordem, setOrdem] = useState('recentes');
  const [modoIA, setModoIA] = useState(true);
  const [mostrarCores, setMostrarCores] = useState(false);
  const [arquivadas, setArquivadas] = useState(false); // ver as peças arquivadas (dá para trazer de volta)
  const [carregando, setCarregando] = useState(false);
  const [erro, setErro] = useState('');

  const carregar = useCallback(async () => {
    setCarregando(true);
    try {
      const [lista, pend, voc] = await Promise.all([
        api.listar({ papel, cor: corFiltro, ordem, status: arquivadas ? 'arquivada' : undefined }),
        api.lote('pendentes'),
        vocab ? Promise.resolve(vocab) : api.vocabulario(),
      ]);
      setPecas(lista);
      setPendentes(pend.total);
      setLendo(pend.total - pend.fichas_prontas);
      setVocab(voc);
      setErro('');
    } catch (e: any) {
      setErro(e.message);
    } finally {
      setCarregando(false);
    }
  }, [papel, corFiltro, ordem, vocab, arquivadas]);

  useFocusEffect(useCallback(() => { carregar(); }, [carregar]));
  // enquanto a IA lê peças recém-cadastradas, atualiza sozinho (só com a aba aberta)
  useFocusEffect(useCallback(() => {
    if (lendo === 0) return;
    const t = setInterval(carregar, 5000);
    return () => clearInterval(t);
  }, [lendo, carregar]));

  const papeis = vocab ? Object.entries(vocab.papel) : [];

  return (
    <View style={{ flex: 1, backgroundColor: cor.fundo }}>
      {pendentes > 0 && (
        <Pressable style={st.faixa} onPress={() => router.push('/lote/pendentes')}>
          <Text style={st.faixaTexto}>
            {lendo > 0
              ? `A IA está lendo ${lendo} ${lendo === 1 ? 'peça' : 'peças'}… · ${pendentes - lendo} para conferir ›`
              : `${pendentes} ${pendentes === 1 ? 'peça esperando' : 'peças esperando'} você conferir ›`}
          </Text>
        </Pressable>
      )}

      <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ flexGrow: 0, flexShrink: 0 }} contentContainerStyle={st.filtros}>
        <Chip texto="Todas" ativo={!papel} onPress={() => setPapel(undefined)} />
        {papeis.map(([id, nome]) => (
          <Chip key={id} texto={nome} ativo={papel === id} onPress={() => setPapel(papel === id ? undefined : id)} />
        ))}
      </ScrollView>
      <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ flexGrow: 0, flexShrink: 0 }} contentContainerStyle={st.filtros}>
        <Chip texto={corFiltro ? `Cor: ${rotulo(corFiltro)} ✕` : 'Cor'} ativo={!!corFiltro || mostrarCores}
          onPress={() => (corFiltro ? setCorFiltro(undefined) : setMostrarCores(!mostrarCores))} />
        {ORDENS.map((o) => <Chip key={o.id} texto={o.nome} ativo={ordem === o.id} onPress={() => setOrdem(o.id)} />)}
        <Chip texto="Arquivadas" ativo={arquivadas} onPress={() => setArquivadas(!arquivadas)} />
      </ScrollView>
      {/* mesma chave da tela Peça: as duas opções à vista, a escolhida em destaque */}
      <View style={st.chave}>
        <Text style={st.chaveRotulo}>Mostrar:</Text>
        <Chip texto="Foto IA" ativo={modoIA} onPress={() => setModoIA(true)} />
        <Chip texto="Original" ativo={!modoIA} onPress={() => setModoIA(false)} />
      </View>
      {mostrarCores && !corFiltro && vocab && (
        <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ flexGrow: 0, flexShrink: 0 }} contentContainerStyle={st.filtros}>
          {vocab.cor.map((c) => (
            <Chip key={c} texto={rotulo(c)} onPress={() => { setCorFiltro(c); setMostrarCores(false); }} />
          ))}
        </ScrollView>
      )}

      {!!erro && <Text style={st.vazio}>{erro}</Text>}
      <FlatList
        data={pecas}
        keyExtractor={(p) => String(p.id)}
        numColumns={3}
        contentContainerStyle={{ padding: 8 }}
        refreshControl={<RefreshControl refreshing={carregando} onRefresh={carregar} />}
        ListEmptyComponent={
          !carregando && !erro ? (
            <Text style={st.vazio}>
              {arquivadas ? 'Nenhuma peça arquivada.'
                : papel || corFiltro ? 'Nenhuma peça com esse filtro.' : 'Seu armário está vazio. Cadastre peças no +.'}
            </Text>
          ) : undefined
        }
        renderItem={({ item }) => (
          <Pressable style={st.celula} onPress={() => router.push(`/peca/${item.id}`)} role="button"
            aria-label={`${rotulo(item.tipo)} ${rotulo(item.cor_principal)}, usada ${item.usos} ${item.usos === 1 ? 'vez' : 'vezes'}`}>
            <FotoPeca peca={item} modoIA={modoIA} />
            <Text style={st.usos}>usada {item.usos}×</Text>
            <Text style={st.nome} numberOfLines={1}>{rotulo(item.tipo)}</Text>
          </Pressable>
        )}
      />
    </View>
  );
}

const st = StyleSheet.create({
  faixa: { backgroundColor: cor.destaque, padding: 12 },
  faixaTexto: { color: '#fff', fontWeight: '600', textAlign: 'center' },
  filtros: { gap: 6, paddingHorizontal: 12, paddingTop: 8, paddingBottom: 2, alignItems: 'center' },
  chave: { flexDirection: 'row', gap: 6, alignItems: 'center', paddingHorizontal: 12, paddingTop: 6 },
  chaveRotulo: { fontSize: 13, color: cor.textoSuave },
  vazio: { color: cor.textoSuave, textAlign: 'center', padding: 32 },
  celula: { flex: 1 / 3, padding: 4 },
  usos: { position: 'absolute', top: 10, right: 10, backgroundColor: 'rgba(255,255,255,0.9)', fontSize: 11,
    fontWeight: '700', color: cor.texto, paddingHorizontal: 6, paddingVertical: 2, borderRadius: 6, overflow: 'hidden' },
  nome: { fontSize: 12, color: cor.textoSuave, marginTop: 4, textAlign: 'center' },
});
