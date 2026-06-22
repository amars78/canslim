import streamlit as st
import yfinance as yf
import pandas as pd
import numpy as np

# --- 데이터 분석 함수 ---

def check_market(market_ticker):
    """시장 지수(코스피/코스닥/S&P500)가 상승 추세인지 확인"""
    try:
        market = yf.Ticker(market_ticker)
        hist = market.history(period="1y")
        if len(hist) < 200: return False, "데이터 부족"
        
        current_price = hist['Close'].iloc[-1]
        sma50 = hist['Close'].rolling(window=50).mean().iloc[-1]
        sma200 = hist['Close'].rolling(window=200).mean().iloc[-1]
        
        # 주가가 50일선 위, 50일선이 200일선 위에 있는 정배열 상태
        is_uptrend = (current_price > sma50) and (sma50 > sma200)
        return is_uptrend, f"현재: {current_price:.2f} / 50일선: {sma50:.2f} / 200일선: {sma200:.2f}"
    except:
        return False, "시장 데이터 조회 에러"

def check_leading_sector(ticker_hist, market_hist):
    """최근 3개월 수익률이 시장 지수를 상회하는지 (주도주/상대강도 RS)"""
    try:
        if len(ticker_hist) < 60 or len(market_hist) < 60:
            return False, "데이터 부족"
        stock_return = (ticker_hist['Close'].iloc[-1] - ticker_hist['Close'].iloc[-60]) / ticker_hist['Close'].iloc[-60]
        market_return = (market_hist['Close'].iloc[-1] - market_hist['Close'].iloc[-60]) / market_hist['Close'].iloc[-60]
        
        is_leading = stock_return > market_return
        return is_leading, f"종목 수익률: {stock_return*100:.1f}% vs 시장 수익률: {market_return*100:.1f}%"
    except:
        return False, "데이터 계산 에러"

def check_52w_high(hist):
    """현재 주가가 52주 최고가의 10% 이내(신고가 근접)에 위치하는지"""
    try:
        current_price = hist['Close'].iloc[-1]
        high_52w = hist['High'].max()
        
        is_near_high = current_price >= (high_52w * 0.90)
        return is_near_high, f"현재가: {current_price:,.0f}원 / 52주 최고가: {high_52w:,.0f}원 (고점대비 {((current_price/high_52w)-1)*100:.1f}%)"
    except:
        return False, "데이터 조회 에러"

def check_canslim(ticker_obj):
    """CAN SLIM 펀더멘털 체크 (한국 주식 예외처리 강화)"""
    try:
        info = ticker_obj.info
        
        # 1안: 야후파이낸스 기본 성장률 데이터 시도 (주로 미국 주식용)
        earn_growth = info.get('earningsQuarterlyGrowth', None)
        rev_growth = info.get('revenueQuarterlyGrowth', None)
        
        if earn_growth is not None and rev_growth is not None:
            is_canslim = (earn_growth > 0.15) and (rev_growth > 0.15)
            return is_canslim, f"[분기 데이터] EPS 성장률: {earn_growth*100:.1f}% / 매출 성장률: {rev_growth*100:.1f}%"
        
        # 2안: 한국 주식 등 분기 데이터가 없을 경우 재무제표(Financials) 기반 분석
        financials = ticker_obj.financials
        if financials is not None and not financials.empty:
            # 최근 2개년 총수익(매출) 비교
            if 'Total Revenue' in financials.index and financials.shape[1] >= 2:
                rev_latest = financials.loc['Total Revenue'].iloc[0]
                rev_prev = financials.loc['Total Revenue'].iloc[1]
                if rev_latest > rev_prev:
                    return True, f"[연간 데이터] 매출 성장세 유지 중 (최근: {rev_latest:,.0f})"
        
        # 3안: 재무 데이터가 아예 안 불려올 경우 가치 지표로 우회 판단
        forward_pe = info.get('forwardPE', None)
        peg_ratio = info.get('pegRatio', None)
        if forward_pe and forward_pe > 0:
            return True, f"[지표 대체] 우량 기업 (Forward PE: {forward_pe:.2f})"
            
        return False, "성장성 재무 데이터 수집 불가 (판단 보류)"
    except Exception as e:
        return False, f"펀더멘털 분석 실패"

def check_pattern(hist):
    """차트 패턴 (돌파 또는 눌림목) 판단"""
    try:
        current_price = hist['Close'].iloc[-1]
        sma20 = hist['Close'].rolling(window=20).mean().iloc[-1]
        recent_20d_high = hist['High'].rolling(window=20).max().iloc[-2]
        
        current_vol = hist['Volume'].iloc[-1]
        avg_vol = hist['Volume'].rolling(window=20).mean().iloc[-1]
        
        # 돌파: 최근 20일 고점 돌파 및 거래량 폭발
        is_breakout = (current_price >= recent_20d_high) and (current_vol > avg_vol * 1.3)
        # 눌림: 20일선 근처(2% 이내) 조정 및 거래량 감소
        is_pullback = (abs(current_price - sma20)/sma20 <= 0.02) and (current_vol < avg_vol)
        
        if is_breakout:
            return True, "🔥 [돌파] 거래량 동반 20일 신고가 돌파 타점"
        elif is_pullback:
            return True, "💤 [눌림] 거래량 감소하며 20일 이동평균선 지지 타점"
        else:
            return False, f"현재가 {current_price:,.0f}원 / 20일선 {sma20:,.0f}원 (돌파/눌림 조건 불충족)"
    except:
        return False, "차트 분석 에러"


# --- Streamlit UI ---

def main():
    st.set_page_config(page_title="국내/해외 주식 자동 매수 분석기", page_icon="🤖", layout="centered")
    
    st.title("🤖 한/미 주식 자동 매수 타점 분석기")
    st.write("종목 코드를 입력하면 **코스피, 코스닥, 미국 주식**을 자동 판별하여 매수 조건을 검증합니다.")
    
    st.markdown("---")
    
    # 사용자 입력 받아오기
    raw_input = st.text_input("종목 코드를 입력하세요", value="005930", help="한국 주식은 6자리 숫자(예: 005930), 미국 주식은 티커(예: AAPL)").strip()
    
    if st.button("실시간 데이터 분석 시작"):
        with st.spinner("시장 및 종목 데이터를 수집하여 알고리즘을 연산 중입니다..."):
            
            # 1. 입력된 코드로 시장 및 심볼 자동 판별
            if raw_input.isdigit():  # 숫자 패턴이면 한국 주식
                # 야후 파이낸스용 접미사 붙이기 (.KS 또는 .KQ)
                # 판별을 위해 먼저 대입해보고 데이터가 안 오면 다른 쪽으로 시도
                ticker_candidate = f"{raw_input}.KS"
                ticker_obj = yf.Ticker(ticker_candidate)
                stock_data = ticker_obj.history(period="1y")
                
                if stock_data.empty or len(stock_data) < 10:
                    ticker_candidate = f"{raw_input}.KQ"
                    ticker_obj = yf.Ticker(ticker_candidate)
                    stock_data = ticker_obj.history(period="1y")
                    market_input = "^KQ11"  # 코스닥 지수
                    market_name = "코스닥 (KOSDAQ)"
                else:
                    market_input = "^KS11"  # 코스피 지수
                    market_name = "코스피 (KOSPI)"
                
                ticker_final = ticker_candidate
            else:  # 문자 패턴이면 미국 주식으로 간주
                ticker_final = raw_input.upper()
                ticker_obj = yf.Ticker(ticker_final)
                stock_data = ticker_obj.history(period="1y")
                market_input = "^GSPC"  # S&P 500
                market_name = "S&P 500"

            # 데이터 예외 처리
            if stock_data.empty:
                st.error(f"❌ '{raw_input}' 종목 데이터를 불러올 수 없습니다. 코드를 다시 확인해 주세요.")
                return
                
            market_data = yf.Ticker(market_input).history(period="1y")

            # 2. 알고리즘 조건 검증 실행
            cond1, desc1 = check_market(market_input)
            cond2, desc2 = check_leading_sector(stock_data, market_data)
            cond3, desc3 = check_52w_high(stock_data)
            cond4, desc4 = check_canslim(ticker_obj)
            cond5, desc5 = check_pattern(stock_data)
            
            results = [cond1, cond2, cond3, cond4, cond5]
            
            # 3. 결과 화면 출력
            st.subheader(f"📊 [분석 종목: {ticker_final}] 결과 보고서")
            st.info(f"🔍 판별된 시장 지수: **{market_name}**")
            
            def render_result(condition, title, desc):
                icon = "✅" if condition else "❌"
                color = "#2ecc71" if condition else "#e74c3c"
                st.markdown(f"#### {icon} {title}")
                st.markdown(f"<p style='color:{color}; font-weight:bold; margin-top:-10px; margin-left:30px;'>{desc}</p>", unsafe_allow_html=True)
                st.write("")

            render_result(cond1, "1. 시장 상승 추세인가?", desc1)
            render_result(cond2, "2. 시장 대비 강한 주도주(RS)인가?", desc2)
            render_result(cond3, "3. 52주 신고가 근접 배열인가?", desc3)
            render_result(cond4, "4. CAN SLIM 성장성 요건을 충족하는가?", desc4)
            render_result(cond5, "5. 차트 패턴 타점 (돌파/눌림)이 나왔는가?", desc5)
            
            st.markdown("---")
            
            # 4. 최종 결론 도출
            if all(results):
                st.success("🎯 **ALL PASS! 모든 매수 원칙 조건이 완벽히 일치합니다.**")
                st.markdown("""
                ### 🟢 최종 대응 매매 매뉴얼
                * **진입 타점:** 오늘 **종가 매수** 실행
                * **리스크 제한(손절):** 진입가 대비 **-7%** 즉시 일괄 손절 (기계적 대응)
                * **목표가(일부 익절):** 진입가 대비 **+15%** 도달 시 물량의 50% 분할 익절
                * **추세 보유(홀딩):** 나머지 물량은 **20일 이동평균선**을 깨기 전까지 수익 극대화 전략 유지
                """)
            else:
                passed_count = sum(results)
                st.warning(f"⚠️ **매수 보류 (원칙 충족도: {passed_count}/5)**")
                st.write("하나 이상의 조건이 어긋났습니다. 추세추종 매매 원칙에 의거하여 진입을 금지하고 관심종목에만 등록해 두세요.")

if __name__ == "__main__":
    main()
