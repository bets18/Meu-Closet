import { useEffect, useMemo, useState } from 'react';
import { FlatList, Modal, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';

import { Botao, Chip, FotoPeca } from '@/components/ui';
import { api, type Peca, type Vocabulario } from '@/lib/api';
import { rotulo } from '@/lib/rotulos';
import { cor } from '@/lib/tema';

// Duas colunas alinhadas por linha: o corpo à esquerda (blusa, calça, calçado) e, ao lado de cada um,
// a peça de apoio (casaco ao lado da blusa, bolsa ao lado da calça, acessórios ao lado do calçado).
type Linha = { meio: Peca[]; lado: Peca[] };

function montarLinhas(pecas: Peca[]): Linha[] {
  const de = (...papeis: string[]) => pecas.filter((p) => papeis.includes(p.papel ?? ''));
  const conhecidos = ['parte_de_cima', 'peca_unica', 'camada_externa', 'parte_de_baixo', 'bolsa', 'calcado', 'acessorio'];
  const linhas: Linha[] = [
    { meio: de('parte_de_cima', 'peca_unica'), lado: de('camada_externa') },
    { meio: de('parte_de_baixo'), lado: de('bolsa') },
    { meio: [...de('calcado'), ...pecas.filter((p) => !conhecidos.includes(p.papel ?? ''))], lado: de('acessorio') },
  ];
  // linha sem peça no corpo (ex.: vestido, sem calça): o que estava ao lado sobe para a linha de cima
  for (let i = linhas.length - 1; i > 0; i--) {
    if (!linhas[i].meio.length) {
      linhas[i - 1].lado.push(...linhas[i].lado);
      linhas.splice(i, 1);
    }
  }
  return linhas.filter((l) => l.meio.length || l.lado.length);
}

/**
 * As peças do look uma em cima da outra (cima, baixo, pés), sem gerar imagem.
 * Com `editando`, cada peça vira botão de trocar (abre o armário filtrado) e ganha um ✕.
 */
export function LookEmpilhado({ pecas, editando, aoTrocar, largura = 105 }: {
  pecas: Peca[];
  editando?: boolean;
  aoTrocar?: (ids: number[]) => void;
  largura?: number;
}) {
  const [escolhendo, setEscolhendo] = useState<{ papel?: string; trocar?: number } | null>(null);
  const linhas = montarLinhas(pecas);
  const temLado = linhas.some((l) => l.lado.length);
  const lateral = largura * 0.8;
  const ids = pecas.map((p) => p.id);

  function escolheu(nova: Peca) {
    // a nova peça entra no lugar da que foi tocada, ou da que tem o mesmo papel (fora acessórios)
    const sai = escolhendo?.trocar ?? (nova.papel !== 'acessorio' ? pecas.find((p) => p.papel === nova.papel)?.id : undefined);
    aoTrocar?.([...ids.filter((i) => i !== sai && i !== nova.id), nova.id]);
    setEscolhendo(null);
  }

  const item = (p: Peca, w: number) => (
    <Pressable
      key={p.id}
      disabled={!editando}
      role={editando ? 'button' : undefined}
      aria-label={editando ? `Trocar ${rotulo(p.tipo)}` : rotulo(p.tipo)}
      onPress={() => setEscolhendo({ papel: p.papel ?? undefined, trocar: p.id })}
      style={{ width: w }}>
      <FotoPeca peca={p} modoIA semAviso estilo={{ width: w, backgroundColor: 'transparent' }} />
      {editando && (
        <>
          <Pressable hitSlop={8} style={st.tirar} role="button" aria-label={`Tirar ${rotulo(p.tipo)} do look`}
            onPress={() => aoTrocar?.(ids.filter((i) => i !== p.id))}>
            <Text style={st.tirarTexto}>✕</Text>
          </Pressable>
          <Text style={st.trocar}>trocar</Text>
        </>
      )}
    </Pressable>
  );

  return (
    <View>
      <View style={st.palco}>
        {linhas.map((l, n) => (
          <View key={n} style={st.linha}>
            <View style={{ width: largura, alignItems: 'center' }}>{l.meio.map((p) => item(p, largura))}</View>
            {temLado && (
              <View style={[st.lado, { width: lateral }]}>
                {l.lado.map((p) => item(p, l.lado.length > 1 ? lateral * 0.7 : lateral))}
              </View>
            )}
          </View>
        ))}
      </View>
      {editando && (
        <Botao titulo="+ Pôr outra peça" tipo="texto" onPress={() => setEscolhendo({})} />
      )}
      <EscolherPeca
        key={`${escolhendo?.papel}-${escolhendo?.trocar}`}
        aberto={!!escolhendo}
        papelInicial={escolhendo?.papel}
        jaNoLook={ids}
        aoEscolher={escolheu}
        aoFechar={() => setEscolhendo(null)}
      />
    </View>
  );
}

/** Armário em tela cheia para escolher uma peça (abre já filtrado no papel da peça tocada). */
function EscolherPeca({ aberto, papelInicial, jaNoLook, aoEscolher, aoFechar }: {
  aberto: boolean; papelInicial?: string; jaNoLook: number[];
  aoEscolher: (p: Peca) => void; aoFechar: () => void;
}) {
  const [pecas, setPecas] = useState<Peca[]>([]);
  const [vocab, setVocab] = useState<Vocabulario | null>(null);
  const [papel, setPapel] = useState<string | undefined>(papelInicial);

  useEffect(() => {
    if (!aberto) return;
    Promise.all([api.listar(), api.vocabulario()]).then(([l, v]) => { setPecas(l); setVocab(v); }).catch(() => {});
  }, [aberto]);

  const lista = useMemo(
    () => pecas.filter((p) => (!papel || p.papel === papel) && !jaNoLook.includes(p.id)),
    [pecas, papel, jaNoLook],
  );

  return (
    <Modal visible={aberto} animationType="slide" presentationStyle="pageSheet" onRequestClose={aoFechar}>
      <View style={{ flex: 1, backgroundColor: cor.fundo }}>
        <View style={st.topoModal}>
          <Text style={st.tituloModal}>Escolha a peça</Text>
          <Botao titulo="Fechar" tipo="texto" onPress={aoFechar} />
        </View>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ flexGrow: 0, flexShrink: 0 }}
          contentContainerStyle={{ gap: 6, paddingHorizontal: 12, paddingBottom: 8 }}>
          <Chip texto="Todas" ativo={!papel} onPress={() => setPapel(undefined)} />
          {vocab && Object.entries(vocab.papel).map(([id, nome]) => (
            <Chip key={id} texto={nome} ativo={papel === id} onPress={() => setPapel(id)} />
          ))}
        </ScrollView>
        <FlatList
          data={lista}
          numColumns={3}
          keyExtractor={(p) => String(p.id)}
          contentContainerStyle={{ padding: 8 }}
          ListEmptyComponent={<Text style={st.vazio}>Nenhuma peça desse tipo no armário.</Text>}
          renderItem={({ item }) => (
            <Pressable style={{ width: '33.33%', padding: 4 }} onPress={() => aoEscolher(item)}
              role="button" aria-label={`Escolher ${rotulo(item.tipo)}`}>
              <FotoPeca peca={item} modoIA semAviso />
              <Text style={st.nome} numberOfLines={1}>{rotulo(item.tipo)}</Text>
            </Pressable>
          )}
        />
      </View>
    </Modal>
  );
}

const st = StyleSheet.create({
  palco: { alignItems: 'center', backgroundColor: cor.fundoFoto, borderRadius: 16, paddingVertical: 8 },
  linha: { flexDirection: 'row', alignItems: 'center', gap: 4 },
  lado: { gap: 6, alignItems: 'center' },
  tirar: { position: 'absolute', top: 6, right: 6, width: 26, height: 26, borderRadius: 13,
    backgroundColor: cor.texto, alignItems: 'center', justifyContent: 'center' },
  tirarTexto: { color: '#fff', fontSize: 13, fontWeight: '700' },
  trocar: { position: 'absolute', bottom: 6, alignSelf: 'center', fontSize: 11, color: '#fff', overflow: 'hidden',
    backgroundColor: cor.destaque, paddingHorizontal: 8, paddingVertical: 2, borderRadius: 999 },
  topoModal: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', padding: 16 },
  tituloModal: { fontSize: 18, fontWeight: '700', color: cor.texto },
  vazio: { padding: 24, textAlign: 'center', color: cor.textoSuave },
  nome: { fontSize: 12, color: cor.textoSuave, textAlign: 'center', marginTop: 2 },
});
