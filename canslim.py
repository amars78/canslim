import streamlit as st
import yfinance as yf
import pandas as pd
import numpy as np
import datetime

# --- 데이터 분석 함수 ---

def check_market(market_ticker="^GSPC"): # 기본값 S&P 500
    try:
        market = yf.Ticker(market_ticker)
        hist = market.history(period="1y")
        if len(hist) < 200: return False, "데이터 부족"
        
        current_price = hist['Close'].iloc[-1]
        sma50 = hist['Close'].rolling(window=50).mean().iloc[-1]
        sma200 = hist['Close'].rolling(window=200).mean().iloc[-1]
        
        is_uptrend = (current_price > sma50) and (sma50 > sma200)
        return is_uptrend, f"현재: {current_price:.2f} / 50일선: {sma50:.2f}"
    except:
        return False, "조회 에러"

def check_leading_sector(ticker_hist, market_hist):
    try:
        # 최근 60영업일(약 3개월) 수익률 비교 (상대강도 RS)
        stock_return = (ticker_hist['Close'].iloc[-1] - ticker_hist['Close'].iloc[-60]) / ticker_hist['Close'].iloc[-60]
        market_return = (market_hist['Close'].iloc[-1] - market_hist['Close'].iloc[-60]) / market_hist['Close'].iloc[-60]
        
        is_leading = stock_return > market_return
        return is_leading, f"종목 수익률: {stock_return*100:.1f}% vs 시장 수익률: {market_return*100:.1f}%"
    except:
        return False, "데이터 부족"

def check_52w_high(hist):
    try:
        current_price = hist['Close'].iloc[-1]
        high_52w = hist['High'].max()
        
        # 52주 신고가의 -10% 이내에 있는지 (신고가 근접)
        is_near_high = current_price >= (high_52w * 0.90)
        return is_near_high, f"현재: {current_price:.2f} / 52주 최고가: {high_52w:.2f}"
    except:
        return False, "조회 에러"

def check_canslim(ticker):
    try:
        stock = yf.Ticker(ticker)
        info = stock.info
        
        # 분기별 수익 성장률(EPS) 및 매출 성장률 (20% 이상 기준)
        earn_growth = info.get('earningsQuarterlyGrowth', 0) or 0
        rev_growth = info.get('revenueQuarterlyGrowth', 0) or 0
        
        is_canslim = (earn_growth > 0.20) and (rev_growth > 0.20)
        return is_canslim, f"EPS 성장률: {earn_growth*100:.1f}% / 매출 성장률: {rev_growth*100:.1f}%"
    except:
        return False, "펀더멘털 데이터 부족"

def check_pattern(hist):
    try:
        current_price = hist['Close'].iloc[-1]
        sma20 = hist['Close'].rolling(window=20).mean().iloc[-1]
        recent_20d_high = hist['High'].rolling(window=20).max().iloc[-2] # 전일까지의 20일 고점
        
        current_vol = hist['Volume'].iloc[-1]
        avg_vol = hist['Volume'].rolling(window=20).mean().iloc[-1]
        
        # 1. 돌파 (Breakout): 최근 20일 고점 돌파 & 거래량 평균 이상
        is_breakout = (current_price > recent_20d_high) and (current_vol > avg_vol * 1.5)
        
        # 2. 눌림 (Pullback): 20일선 근처(+/- 2%) & 거래량 평균 이하
        is_pullback = (abs(current_price - sma20)/sma20 < 0.02) and (current_vol < avg_vol)
        
        if is_breakout:
            return True, "거래량 동반 20일 고점 돌파"
        elif is_pullback:
            return True, "거래량 감소 20일선 눌림목"
        else:
            return False, "뚜렷한 돌파나 눌림 없음"
    except:
        return False, "차트 분석 에러"


# --- Streamlit UI ---

def main():
    st.set_page_config(page_title="자동 매수 타점 분석기", page_icon="🤖", layout="centered")
    
    st.title("🤖 주식 자동 매수 타점 분석기")
    st.write("종목 코드를 입력하면 **오닐의 CAN SLIM 및 추세추종 알고리즘**을 기반으로 데이터를 자동 수집하여 합격 여부를 판별합니다.")
    
    st.markdown("---")
    
    ticker_input = st.text_input("종목 코드를 입력하세요 (예: AAPL, TSLA, 005930.KS)", value="AAPL")
    market_input = "^GSPC" if not ticker_input.endswith(".KS") else "^KS11" # 한국 주식은 코스피 기준
    
    if st.button("분석 시작"):
        with st.spinner("데이터를 수집하고 분석 중입니다..."):
            
            # 데이터 수집
            try:
                stock_data = yf.Ticker(ticker_input).history(period="1y")
                market_data = yf.Ticker(market_input).history(period="1y")
                
                if stock_data.empty:
                    st.error("유효하지 않은 종목 코드입니다.")
                    return
            except Exception as e:
                st.error("데이터를 불러오는 중 오류가 발생했습니다.")
                return

            # 알고리즘 판단 실행
            cond1, desc1 = check_market(market_input)
            cond2, desc2 = check_leading_sector(stock_data, market_data)
            cond3, desc3 = check_52w_high(stock_data)
            cond4, desc4 = check_canslim(ticker_input)
            cond5, desc5 = check_pattern(stock_data)
            
            results = [cond1, cond2, cond3, cond4, cond5]
            
            # 결과 출력
            st.subheader(f"📊 {ticker_input} 분석 결과")
            
            # 컨테이너와 컬럼을 사용한 UI
            def render_result(condition, title, desc):
                icon = "✅" if condition else "❌"
                color = "green" if condition else "red"
                st.markdown(f"**{icon} {title}**")
                st.caption(f"<span style='color:{color}'>{desc}</span>", unsafe_allow_html=True)
                st.write("")

            render_result(cond1, "1. 시장 상승", f"시장({market_input}) 정배열 여부: {desc1}")
            render_result(cond2, "2. 주도주(RS) 판단", f"최근 3개월 상대강도: {desc2}")
            render_result(cond3, "3. 52주 신고가 근접", f"고점 대비 10% 이내: {desc3}")
            render_result(cond4, "4. CAN SLIM 펀더멘털", f"EPS/매출 성장률 20% 이상: {desc4}")
            render_result(cond5, "5. 차트 패턴 (돌파/눌림)", f"수급 및 이평선 기준: {desc5}")
            
            st.markdown("---")
            
            # 최종 결론
            if all(results):
                st.success("🎯 **ALL PASS! 완벽한 매수 조건입니다.**")
                st.markdown("""
                ### 🟢 매매 실행 전략
                * **진입:** 지금 즉시 **종가 매수**
                * **손절:** 진입가 대비 **-7%** 도달 시 무조건 매도
                * **익절:** 진입가 대비 **+15%** 도달 시 절반 매도
                * **보유:** 남은 물량은 **20일 이동평균선** 이탈 전까지 홀딩
                """)
            else:
                passed_count = sum(results)
                st.warning(f"⚠️ **조건 미달 (합격: {passed_count}/5)**")
                st.write("모든 조건을 만족하지 못했습니다. 진입을 보류하고 관심종목에 담아두세요.")

if __name__ == "__main__":
    main()