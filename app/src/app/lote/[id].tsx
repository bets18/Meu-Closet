import { router, useFocusEffect, useLocalSearchParams } from 'expo-router';
import { useCallback, useRef, useState } from 'react';
import { Alert, FlatList, Platform, Pressable, StyleSheet, Text, View } from 'react-native';
import { useHeaderHeight } from 'expo-router/react-navigation';

import { Botao, FotoPeca } from '@/components/ui';
import { api, type Lote, type Peca } from '@/lib/api';
import { rotulo, STATUS_TEXTO } from '@/lib/rotulos';
import { AvisoCredito } from '@/components/aviso-credito';
import { cor } from '@/lib/tema';

// Acompanha um cadastro em lote (ou "pendentes": tudo que ainda não foi para o armário).
export default function ConferirLote() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const [lote, setLote] = useState<Lote | null>(null);
  const [erro, setErro] = useState('');
  const [confirmando, setConfirmando] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  // havia peça para conferir: quando a última for confirmada, vai para o Armário
  const tinhaParaConferir = useRef(false);
  // No iOS o cabeçalho é translúcido e fica por cima do conteúdo: empurra a tela para baixo dele.
  const alturaCabecalho = useHeaderHeight();
  const topo = Platform.OS === 'ios' ? alturaCabecalho : 0;

  const carregar = useCallback(async () => {
    try {
      const l = await api.lote(id);
      const faltam = l.pecas.some((p) => ['processando', 'salvando', 'em_revisao'].includes(p.status));
      if (tinhaParaConferir.current && !faltam) {
        router.replace('/armario');
        return;
      }
      tinhaParaConferir.current = faltam;
      setLote(l);
      setErro('');
      // continua atualizando enquanto a IA ainda trabalha
      const trabalhando = l.pecas.some(
        (p) => p.status === 'processando' || p.status === 'salvando' || (p.foto_ia_status === 'pendente' && !p.foto_ia_no_lote),
      );
      if (trabalhando) timer.current = setTimeout(carregar, 3000);
    } catch (e: any) {
      setErro(e.message);
      timer.current = setTimeout(carregar, 6000);
    }
  }, [id]);

  useFocusEffect(
    useCallback(() => {
      carregar();
      return () => {
        if (timer.current) clearTimeout(timer.current);
      };
    }, [carregar]),
  );

  // pede confirmação quando há peça com dúvida da IA ou parecida com outra (heurística 5, prevenir erros)
  function pedirConfirmarTodas() {
    const revisar = lote?.pecas.filter((p) => p.status === 'em_revisao'
      && ((p.confianca && p.confianca !== 'alta' && p.duvidas.length > 0) || p.semelhantes_a_conferir > 0)) ?? [];
    if (!revisar.length) return confirmarTodas();
    const n = revisar.length;
    Alert.alert(
      'Confirmar mesmo assim?',
      `${n} ${n === 1 ? 'peça tem' : 'peças têm'} dúvida da IA ou ${n === 1 ? 'parece' : 'parecem'} com outra (marcadas com ⚠ ou ⧉). `
        + 'Se confirmar, vão para o armário como estão.',
      [{ text: 'Conferir antes', style: 'cancel' }, { text: 'Confirmar todas', onPress: confirmarTodas }],
    );
  }

  async function confirmarTodas() {
    setConfirmando(true);
    try {
      await api.confirmarTodas(id === 'pendentes' ? undefined : id);
      router.replace('/armario');
    } catch (e: any) {
      Alert.alert('Não deu para confirmar', e.message);
    } finally {
      setConfirmando(false);
    }
  }

  if (!lote) return <Text style={[st.info, { marginTop: topo }]}>{erro || 'Carregando…'}</Text>;

  const paraConferir = lote.por_status.em_revisao ?? 0;
  const naFila = (lote.por_status.processando ?? 0) + (lote.por_status.salvando ?? 0);
  const pct = lote.total ? lote.fichas_prontas / lote.total : 0;

  return (
    <View style={{ flex: 1, backgroundColor: cor.fundo, paddingTop: topo }}>
      <View style={{ paddingHorizontal: 16, paddingTop: 8 }}>
        <AvisoCredito />
      </View>
      <View style={st.resumo}>
        <Text style={st.resumoTexto}>
          {naFila > 0
            ? `A IA está lendo as fotos: ${lote.fichas_prontas} de ${lote.total} prontas`
            : lote.total === 0
              ? 'Nada pendente. Tudo já está no armário.'
              : `Fichas prontas. Confira e confirme.`}
        </Text>
        <View style={st.barra}>
          <View style={[st.barraCheia, { width: `${pct * 100}%` }]} />
        </View>
        <Text style={st.sub}>
          Fotos IA: {lote.fotos_ia_prontas} de {lote.total}
          {lote.por_status.erro ? ` · ${lote.por_status.erro} com erro` : ''}
        </Text>
      </View>

      <FlatList
        data={lote.pecas}
        keyExtractor={(p) => String(p.id)}
        contentContainerStyle={{ padding: 12, gap: 10, paddingBottom: 120 }}
        renderItem={({ item }) => <Linha peca={item} aoMudar={carregar} />}
      />

      {paraConferir > 0 && (
        <View style={st.rodape}>
          <Botao
            titulo={`Está tudo certo: confirmar ${paraConferir}`}
            onPress={pedirConfirmarTodas}
            carregando={confirmando}
          />
        </View>
      )}
    </View>
  );
}

function Linha({ peca, aoMudar }: { peca: Peca; aoMudar: () => void }) {
  const cores = { erro: cor.erro, em_revisao: cor.destaque, ativa: cor.ok } as Record<string, string>;
  return (
    <Pressable
      onPress={() => peca.status !== 'processando' && router.push(`/peca/${peca.id}`)}
      role="button" aria-label={`${peca.tipo ? rotulo(peca.tipo) : 'Peça'}: ${STATUS_TEXTO[peca.status]}`}
      style={({ pressed }) => [st.linha, pressed && { opacity: 0.7 }]}>
      <FotoPeca peca={peca} modoIA semAviso estilo={{ width: 64 }} />
      <View style={{ flex: 1, gap: 2 }}>
        <Text style={[st.status, { color: cores[peca.status] ?? cor.textoSuave }]}>{STATUS_TEXTO[peca.status]}</Text>
        {peca.tipo ? (
          <>
            <Text style={st.nome}>
              {rotulo(peca.tipo)} · {rotulo(peca.cor_principal)}
            </Text>
            <Text style={st.sub} numberOfLines={2}>{peca.descricao_curta}</Text>
            {peca.confianca && peca.confianca !== 'alta' && peca.duvidas.length > 0 && (
              <Text style={[st.sub, { color: cor.destaque }]} numberOfLines={1}>⚠ {peca.duvidas[0]}</Text>
            )}
            {peca.semelhantes_a_conferir > 0 && (
              <Text style={[st.sub, { color: cor.destaque, fontWeight: '600' }]} numberOfLines={1}>
                ⧉ parece com outra peça: confira
              </Text>
            )}
          </>
        ) : peca.status === 'erro' ? (
          <Text style={st.sub} numberOfLines={2}>{peca.erro}</Text>
        ) : null}
      </View>
      {peca.status === 'erro' && (
        <Botao titulo="Tentar de novo" tipo="texto" onPress={() => api.tentarDeNovo(peca.id).then(aoMudar)} />
      )}
    </Pressable>
  );
}

const st = StyleSheet.create({
  info: { padding: 24, color: cor.textoSuave, textAlign: 'center' },
  resumo: { padding: 16, gap: 8, borderBottomWidth: 1, borderBottomColor: cor.borda },
  resumoTexto: { fontSize: 15, fontWeight: '600', color: cor.texto },
  barra: { height: 6, backgroundColor: cor.fundoSuave, borderRadius: 3, overflow: 'hidden' },
  barraCheia: { height: 6, backgroundColor: cor.destaque },
  linha: { flexDirection: 'row', gap: 12, alignItems: 'center' },
  status: { fontSize: 12, fontWeight: '600' },
  nome: { fontSize: 15, fontWeight: '600', color: cor.texto },
  sub: { fontSize: 12, color: cor.textoSuave },
  rodape: { position: 'absolute', left: 0, right: 0, bottom: 0, padding: 12, paddingBottom: 32, backgroundColor: cor.fundo,
    borderTopWidth: 1, borderTopColor: cor.borda },
});
