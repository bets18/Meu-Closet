import * as Location from 'expo-location';
import { router, useFocusEffect } from 'expo-router';
import { useCallback, useEffect, useRef, useState } from 'react';
import { ActivityIndicator, Alert, Pressable, ScrollView, StyleSheet, Text, TextInput, View, type ScrollViewInstance } from 'react-native';

import { LookEmpilhado } from '@/components/look';
import { Botao, Escolha } from '@/components/ui';
import { AvisoCredito } from '@/components/aviso-credito';
import { api, type Clima, type Gastos, type Look, type Vocabulario } from '@/lib/api';
import { cor } from '@/lib/tema';

const DIAS = ['domingo', 'segunda', 'terça', 'quarta', 'quinta', 'sexta', 'sábado'];

function saudacao() {
  const h = new Date().getHours();
  return h < 12 ? 'Bom dia' : h < 18 ? 'Boa tarde' : 'Boa noite';
}

// Início: o look do dia pelo clima e pelo compromisso, e o "Usei hoje" (a estilista não repete o que você usou).
export default function Inicio() {
  const [vocab, setVocab] = useState<Vocabulario | null>(null);
  const [clima, setClima] = useState<Clima | null>(null);
  const [climaManual, setClimaManual] = useState<string | null>(null);
  const [semLocal, setSemLocal] = useState(false);
  const [ocasiao, setOcasiao] = useState<string | null>(null);
  const [compromisso, setCompromisso] = useState('');
  const [sugestoes, setSugestoes] = useState<Look[]>([]);
  const [usado, setUsado] = useState<Look | null>(null);
  const [pensando, setPensando] = useState(false);
  const [editando, setEditando] = useState<number | null>(null);
  const [ocupado, setOcupado] = useState<number | null>(null);
  const [gastos, setGastos] = useState<Gastos | null>(null);
  const [periodo, setPeriodo] = useState<'dia' | 'noite' | null>(null);
  const [montarSozinho, setMontarSozinho] = useState(false);
  // depois de montar, rola até as sugestões (elas aparecem embaixo, fora da tela)
  const rolagem = useRef<ScrollViewInstance>(null);
  const alturaSugestoes = useRef(0);

  const carregarHoje = useCallback(() => {
    api.hoje().then((h) => {
      setSugestoes(h.sugestoes);
      setUsado(h.usado);
      setPeriodo(h.periodo);
      setMontarSozinho(h.montar_automatico);
    }).catch(() => {});
    api.gastos().then(setGastos).catch(() => {});
  }, []);

  useFocusEffect(carregarHoje);

  useEffect(() => {
    api.vocabulario().then(setVocab).catch(() => {});
    (async () => {
      try {
        const { granted } = await Location.requestForegroundPermissionsAsync();
        if (!granted) return setSemLocal(true);
        const pos = (await Location.getLastKnownPositionAsync())
          ?? (await Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.Low }));
        setClima(await api.clima(pos.coords.latitude, pos.coords.longitude));
      } catch {
        setSemLocal(true);
      }
    })();
  }, []);

  // look do dia sozinho: só com o app aberto, no máximo 1 de dia (até 16h) e 1 à noite; espera a previsão
  useEffect(() => {
    if (!montarSozinho || pensando || (!clima && !semLocal)) return;
    setMontarSozinho(false);
    montar(true);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [montarSozinho, clima, semLocal]);

  async function montar(automatico = false) {
    setPensando(true);
    setEditando(null);
    try {
      const textoClima = clima ? `${clima.clima} (${clima.texto})` : climaManual ?? undefined;
      setSugestoes(await api.sugerirLooks({
        origem: 'do_dia', ocasiao: ocasiao ?? undefined, clima: textoClima, automatico,
        pedido: compromisso.trim() ? `Compromisso de hoje: ${compromisso.trim()}` : undefined,
      }));
      if (!automatico) {
        setTimeout(() => rolagem.current?.scrollTo({ y: Math.max(0, alturaSugestoes.current - 8), animated: true }), 150);
      }
    } catch (e: any) {
      if (!automatico) Alert.alert('Não deu para montar', e.message);
    } finally {
      setPensando(false);
    }
  }

  async function acao(id: number, f: () => Promise<unknown>) {
    setOcupado(id);
    try {
      await f();
      carregarHoje();
    } catch (e: any) {
      Alert.alert('Não deu', e.message);
    } finally {
      setOcupado(null);
    }
  }

  async function trocar(look: Look, ids: number[]) {
    try {
      const novo = await api.trocarPecasLook(look.id, ids);
      setSugestoes((ls) => ls.map((l) => (l.id === look.id ? novo : l)));
    } catch (e: any) {
      Alert.alert('Não deu para trocar', e.message);
    }
  }

  const hoje = new Date();

  return (
    <ScrollView ref={rolagem} style={{ backgroundColor: cor.fundo }} contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 48 }}
      keyboardShouldPersistTaps="handled" automaticallyAdjustKeyboardInsets>
      <View>
        <Text style={st.titulo}>{saudacao()}!</Text>
        <Text style={st.sub}>{DIAS[hoje.getDay()]}, {hoje.getDate()}/{hoje.getMonth() + 1}</Text>
      </View>

      <View style={st.clima}>
        {clima ? (
          <>
            <Text style={st.temp}>{clima.maxima}° <Text style={st.min}>/ {clima.minima}°</Text></Text>
            <Text style={st.climaTexto}>
              {clima.descricao} · {clima.chuva}% de chuva{clima.vai_chover ? ' · leve guarda-chuva' : ''}
            </Text>
          </>
        ) : semLocal ? (
          <>
            <Text style={st.climaTexto}>Sem a sua região não vejo a previsão. Como está o tempo?</Text>
            {vocab && <Escolha opcoes={vocab.climas} valor={climaManual} onChange={setClimaManual} />}
          </>
        ) : (
          <View style={{ flexDirection: 'row', gap: 8, alignItems: 'center' }}>
            <ActivityIndicator color={cor.destaque} />
            <Text style={st.climaTexto}>Vendo a previsão…</Text>
          </View>
        )}
      </View>

      {usado && (
        <View style={st.cartao}>
          <Text style={st.nome}>Hoje você está usando ✓</Text>
          <Text style={st.sub}>{usado.nome ?? 'Look'}</Text>
          <LookEmpilhado pecas={usado.pecas} largura={80} />
          <Botao titulo="Desfazer" tipo="texto" carregando={ocupado === usado.id}
            onPress={() => acao(usado.id, () => api.desfazerUseiLook(usado.id))} />
        </View>
      )}

      <Text style={st.rotulo}>Qual o compromisso de hoje?</Text>
      {vocab && <Escolha opcoes={vocab.ocasioes} valor={ocasiao} onChange={setOcasiao} />}
      <TextInput
        style={st.caixa}
        value={compromisso}
        onChangeText={setCompromisso}
        placeholder="opcional: ex.: apresentação às 14h, depois barzinho"
        placeholderTextColor={cor.textoSuave}
        multiline
      />
      <Botao
        titulo={sugestoes.length ? `Montar outro look ${periodo === 'noite' ? 'da noite' : 'do dia'}`
          : `Montar o look ${periodo === 'noite' ? 'da noite' : 'do dia'}`}
        carregando={pensando} onPress={() => montar()} />
      {pensando && <Text style={st.sub}>A estilista está olhando o tempo e o seu armário…</Text>}

      <View style={{ gap: 12 }} onLayout={(e) => { alturaSugestoes.current = e.nativeEvent.layout.y; }}>
      {sugestoes.map((l, n) => (
        <View key={l.id} style={st.cartao}>
          <View style={st.cabeca}>
            <Text style={st.nome}>{l.nome ?? `Opção ${n + 1}`}</Text>
            {l.status === 'sugerido' && (
              <Pressable hitSlop={10} onPress={() => setEditando(editando === l.id ? null : l.id)}
                role="button" aria-label={editando === l.id ? 'Terminar de trocar peças' : 'Trocar peças deste look'}
                style={[st.caneta, editando === l.id && { backgroundColor: cor.destaque }]}>
                <Text style={[st.canetaTexto, editando === l.id && { color: '#fff' }]}>
                  {editando === l.id ? 'Pronto' : '✎'}
                </Text>
              </Pressable>
            )}
          </View>
          {!!l.dica && <Text style={st.sub}>{l.dica}</Text>}
          <LookEmpilhado pecas={l.pecas} editando={editando === l.id} aoTrocar={(ids) => trocar(l, ids)} largura={95} />
          {l.usado_hoje ? (
            <Text style={[st.sub, { color: cor.destaque, textAlign: 'center' }]}>Você está usando este ✓</Text>
          ) : (
            <Botao titulo="Usei hoje" carregando={ocupado === l.id} desativado={ocupado !== null}
              onPress={() => acao(l.id, () => api.useiLook(l.id))} />
          )}
          {l.status === 'guardado' ? (
            <Botao titulo="Ver no manequim" tipo="texto" onPress={() => router.push(`/look/${l.id}`)} />
          ) : (
            <Botao titulo="Guardar e ver no manequim (US$ 0,04)" tipo="contorno" desativado={ocupado !== null}
              onPress={() => acao(l.id, async () => {
                await api.aprovarLook(l.id);
                router.push(`/look/${l.id}`);
              })} />
          )}
        </View>
      ))}
      </View>
      <AvisoCredito orcamento={gastos?.orcamento ?? null} />
      {gastos && (
        <Text style={st.gasto}>
          Gasto com IA este mês: ~US$ {gastos.mes.custo.toFixed(2).replace('.', ',')} ({gastos.mes.imagens}{' '}
          {gastos.mes.imagens === 1 ? 'imagem' : 'imagens'}). Estimativa; o valor exato fica no AI Studio.
        </Text>
      )}
      {/* raramente usado (trocar a senha ou o endereço), por isso fica no fim e não no topo das abas */}
      <Pressable hitSlop={8} role="link" onPress={() => router.push('/entrar')}>
        <Text style={st.ajustes}>Endereço e senha do app ›</Text>
      </Pressable>
    </ScrollView>
  );
}

const st = StyleSheet.create({
  ajustes: { fontSize: 13, color: cor.destaque, textAlign: 'center', paddingVertical: 8 },
  gasto: { fontSize: 12, color: cor.textoSuave, textAlign: 'center', marginTop: 8 },
  titulo: { fontSize: 24, fontWeight: '700', color: cor.texto },
  sub: { fontSize: 13, color: cor.textoSuave },
  rotulo: { fontSize: 14, fontWeight: '600', color: cor.texto },
  clima: { gap: 6, padding: 14, borderRadius: 16, backgroundColor: cor.fundoFoto },
  temp: { fontSize: 30, fontWeight: '700', color: cor.texto },
  min: { fontSize: 18, fontWeight: '400', color: cor.textoSuave },
  climaTexto: { fontSize: 14, color: cor.texto },
  caixa: { minHeight: 48, borderWidth: 1, borderColor: cor.bordaCampo, borderRadius: 12, padding: 12, fontSize: 16, color: cor.texto },
  cartao: { gap: 10, padding: 12, borderRadius: 16, borderWidth: 1, borderColor: cor.borda },
  cabeca: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  nome: { fontSize: 17, fontWeight: '700', color: cor.texto, flex: 1 },
  caneta: { minWidth: 36, height: 36, paddingHorizontal: 10, borderRadius: 18, backgroundColor: cor.fundoSuave,
    alignItems: 'center', justifyContent: 'center' },
  canetaTexto: { fontSize: 16, color: cor.destaque, fontWeight: '600' },
});
